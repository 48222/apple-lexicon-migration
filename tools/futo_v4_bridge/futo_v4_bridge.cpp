/*
 * FUTO v4 dictionary bridge for Apple Keyboard Migration.
 *
 * This is original glue code, not copied FUTO source. It is compiled against a
 * pinned external FUTO Keyboard checkout and uses the upstream native v4
 * writer/reader implementation. FUTO source is not vendored in this repository.
 *
 * SPDX-License-Identifier: LicenseRef-Proprietary
 */

#include <cstdint>
#include <cstring>
#include <fstream>
#include <iostream>
#include <memory>
#include <string>
#include <vector>

#include "defines.h"
#include "dictionary/header/header_policy.h"
#include "dictionary/header/header_read_write_utils.h"
#include "dictionary/interface/dictionary_header_structure_policy.h"
#include "dictionary/property/historical_info.h"
#include "dictionary/property/ngram_context.h"
#include "dictionary/property/ngram_property.h"
#include "dictionary/property/unigram_property.h"
#include "dictionary/structure/dictionary_structure_with_buffer_policy_factory.h"
#include "dictionary/structure/pt_common/dynamic_pt_writing_utils.h"
#include "dictionary/structure/v4/ver4_dict_buffers.h"
#include "dictionary/structure/v4/ver4_dict_constants.h"
#include "dictionary/structure/v4/ver4_patricia_trie_policy.h"
#include "dictionary/utils/format_utils.h"
#include "utils/int_array_view.h"

namespace latinime {

namespace {

constexpr int MAX_TRIE_SIZE = 8 * 1024 * 1024;
constexpr int MAX_TOKEN_LENGTH = 48;
constexpr char RECORD_MAGIC[] = "FUTOV4IN1\n";

struct Record {
    int order = 0;
    int probability = 0;
    std::vector<std::vector<int>> tokens;
};

struct Handle {
    DictionaryStructureWithBufferPolicy::StructurePolicyPtr policy;
};

bool readU8(std::ifstream &stream, uint8_t *out) {
    return static_cast<bool>(stream.read(reinterpret_cast<char *>(out), 1));
}

bool readU16(std::ifstream &stream, uint16_t *out) {
    uint8_t bytes[2];
    if (!stream.read(reinterpret_cast<char *>(bytes), 2)) return false;
    *out = static_cast<uint16_t>((bytes[0] << 8) | bytes[1]);
    return true;
}

bool readU32(std::ifstream &stream, uint32_t *out) {
    uint8_t bytes[4];
    if (!stream.read(reinterpret_cast<char *>(bytes), 4)) return false;
    *out = (static_cast<uint32_t>(bytes[0]) << 24) |
           (static_cast<uint32_t>(bytes[1]) << 16) |
           (static_cast<uint32_t>(bytes[2]) << 8) |
           static_cast<uint32_t>(bytes[3]);
    return true;
}

bool readRecords(const char *path, std::vector<Record> *out) {
    std::ifstream stream(path, std::ios::binary);
    if (!stream) {
        std::cerr << "cannot open records file: " << path << "\n";
        return false;
    }
    constexpr size_t MAGIC_SIZE = sizeof(RECORD_MAGIC) - 1;
    char magic[MAGIC_SIZE];
    stream.read(magic, MAGIC_SIZE);
    if (std::memcmp(magic, RECORD_MAGIC, MAGIC_SIZE) != 0) {
        std::cerr << "invalid records magic\n";
        return false;
    }
    while (true) {
        uint8_t type = 0;
        if (!readU8(stream, &type)) break;
        if (type != 1 && type != 2) {
            std::cerr << "invalid record type\n";
            return false;
        }
        uint8_t probability = 0;
        uint8_t tokenCount = 0;
        if (!readU8(stream, &probability) || !readU8(stream, &tokenCount)) {
            std::cerr << "truncated record header\n";
            return false;
        }
        if (probability > 255 || tokenCount < 1 || tokenCount > 4) {
            std::cerr << "invalid probability or token count\n";
            return false;
        }
        if ((type == 1 && tokenCount != 1) || (type == 2 && tokenCount < 2)) {
            std::cerr << "record type/token count mismatch\n";
            return false;
        }
        Record record;
        record.order = tokenCount;
        record.probability = probability;
        for (int i = 0; i < tokenCount; i++) {
            uint16_t length = 0;
            if (!readU16(stream, &length) || length == 0 || length > MAX_TOKEN_LENGTH) {
                std::cerr << "invalid token length\n";
                return false;
            }
            std::vector<int> token;
            token.reserve(length);
            for (int j = 0; j < length; j++) {
                uint32_t cp = 0;
                if (!readU32(stream, &cp) || cp > 0x10FFFF) {
                    std::cerr << "invalid code point\n";
                    return false;
                }
                token.push_back(static_cast<int>(cp));
            }
            record.tokens.push_back(std::move(token));
        }
        out->push_back(std::move(record));
    }
    return true;
}

CodePointArrayView asView(const std::vector<int> &token) {
    return CodePointArrayView(token.data(), token.size());
}

WordIdArrayView buildContextAndIds(const DictionaryStructureWithBufferPolicy *policy,
        const std::vector<std::vector<int>> &tokens,
        WordIdArray<MAX_PREV_WORD_COUNT_FOR_N_GRAM> *ids) {
    const int prevCount = static_cast<int>(tokens.size()) - 1;
    if (prevCount <= 0 || prevCount > MAX_PREV_WORD_COUNT_FOR_N_GRAM) {
        return WordIdArrayView();
    }
    int prevWords[MAX_PREV_WORD_COUNT_FOR_N_GRAM][MAX_WORD_LENGTH];
    int lengths[MAX_PREV_WORD_COUNT_FOR_N_GRAM];
    bool bos[MAX_PREV_WORD_COUNT_FOR_N_GRAM];
    for (int i = 0; i < prevCount; i++) {
        const std::vector<int> &token = tokens[tokens.size() - 2 - i];
        if (static_cast<int>(token.size()) > MAX_WORD_LENGTH) return WordIdArrayView();
        std::memcpy(prevWords[i], token.data(), sizeof(int) * token.size());
        lengths[i] = static_cast<int>(token.size());
        bos[i] = false;
    }
    const NgramContext context(prevWords, lengths, bos, static_cast<size_t>(prevCount));
    if (!context.isValid()) return WordIdArrayView();
    const WordIdArrayView view = context.getPrevWordIds(policy, ids, false);
    if (view.contains(NOT_A_WORD_ID)) return WordIdArrayView();
    return view;
}

int createDictionary(const char *dictDir, const char *locale, const char *recordsPath) {
    std::vector<Record> records;
    if (!readRecords(recordsPath, &records)) return 2;

    std::vector<int> localeCodePoints;
    HeaderReadWriteUtils::insertCharactersIntoVector(locale, &localeCodePoints);
    DictionaryHeaderStructurePolicy::AttributeMap attributes;
    HeaderReadWriteUtils::setCodePointVectorAttribute(&attributes, "locale", localeCodePoints);
    HeaderReadWriteUtils::setBoolAttribute(&attributes, "USES_FORGETTING_CURVE", false);
    HeaderReadWriteUtils::setBoolAttribute(&attributes, "HAS_HISTORICAL_INFO", false);

    HeaderPolicy headerPolicy(FormatUtils::VERSION_403, localeCodePoints, &attributes);
    if (!headerPolicy.isValid()) {
        std::cerr << "invalid header policy\n";
        return 2;
    }
    Ver4DictBuffers::Ver4DictBuffersPtr buffers =
            Ver4DictBuffers::createVer4DictBuffers(&headerPolicy, MAX_TRIE_SIZE);
    if (!buffers || !DynamicPtWritingUtils::writeEmptyDictionary(
            buffers->getWritableTrieBuffer(), 0)) {
        std::cerr << "cannot create v4 buffers\n";
        return 2;
    }
    Handle handle;
    handle.policy = DictionaryStructureWithBufferPolicy::StructurePolicyPtr(
            new Ver4PatriciaTriePolicy(std::move(buffers)));

    int unigramCount = 0;
    int ngramCount[5] = {0, 0, 0, 0, 0};
    for (const Record &record : records) {
        if (record.order != 1) continue;
        const UnigramProperty property(false, false, false, false, record.probability,
                HistoricalInfo());
        if (!handle.policy->addUnigramEntry(asView(record.tokens[0]), &property)) {
            std::cerr << "failed to add unigram\n";
            return 3;
        }
        unigramCount++;
    }
    for (const Record &record : records) {
        if (record.order < 2) continue;
        const int prevCount = record.order - 1;
        int prevWords[MAX_PREV_WORD_COUNT_FOR_N_GRAM][MAX_WORD_LENGTH];
        int lengths[MAX_PREV_WORD_COUNT_FOR_N_GRAM];
        bool bos[MAX_PREV_WORD_COUNT_FOR_N_GRAM];
        for (int i = 0; i < prevCount; i++) {
            const std::vector<int> &token = record.tokens[record.order - 2 - i];
            std::memcpy(prevWords[i], token.data(), sizeof(int) * token.size());
            lengths[i] = static_cast<int>(token.size());
            bos[i] = false;
        }
        const NgramContext context(prevWords, lengths, bos, static_cast<size_t>(prevCount));
        std::vector<int> target = record.tokens.back();
        const NgramProperty property(context, std::move(target), record.probability,
                HistoricalInfo());
        if (!handle.policy->addNgramEntry(&property)) {
            std::cerr << "failed to add n-gram\n";
            return 3;
        }
        ngramCount[record.order]++;
    }
    if (!handle.policy->flushWithGC(dictDir)) {
        std::cerr << "failed to flush dictionary\n";
        return 3;
    }
    std::cout << "status=ok\n"
              << "unigrams=" << unigramCount << "\n"
              << "bigrams=" << ngramCount[2] << "\n"
              << "trigrams=" << ngramCount[3] << "\n"
              << "quadgrams=" << ngramCount[4] << "\n";
    return 0;
}

int validateDictionary(const char *dictDir, const char *recordsPath) {
    std::vector<Record> records;
    if (!readRecords(recordsPath, &records)) return 2;

    auto policy = DictionaryStructureWithBufferPolicyFactory::newPolicyForExistingDictFile(
            dictDir, 0, 0, false);
    if (!policy) {
        std::cerr << "cannot open v4 dictionary\n";
        return 2;
    }
    const auto *header = static_cast<const HeaderPolicy *>(
            policy->getHeaderStructurePolicy());
    const auto *attributes = header->getAttributeMap();
    auto boolAttr = [&](const char *key) {
        std::vector<int> cps;
        HeaderReadWriteUtils::insertCharactersIntoVector(key, &cps);
        auto it = attributes->find(cps);
        return it != attributes->end() && it->second.size() == 1 && it->second[0] == '1';
    };
    if (header->getFormatVersionNumber() != FormatUtils::VERSION_403 ||
            boolAttr("HAS_HISTORICAL_INFO") || boolAttr("USES_FORGETTING_CURVE")) {
        std::cerr << "unexpected v4 header\n";
        return 4;
    }

    int expected[5] = {0, 0, 0, 0, 0};
    int missing[5] = {0, 0, 0, 0, 0};
    int mismatch[5] = {0, 0, 0, 0, 0};
    for (const Record &record : records) {
        expected[record.order]++;
        const int targetId = policy->getWordId(asView(record.tokens.back()), false);
        if (targetId == NOT_A_WORD_ID) {
            missing[record.order]++;
            continue;
        }
        int got = NOT_A_PROBABILITY;
        if (record.order == 1) {
            got = policy->getProbabilityOfWord(WordIdArrayView(), targetId);
        } else {
            WordIdArray<MAX_PREV_WORD_COUNT_FOR_N_GRAM> ids;
            const WordIdArrayView idsView =
                    buildContextAndIds(policy.get(), record.tokens, &ids);
            if (idsView.empty()) {
                missing[record.order]++;
                continue;
            }
            got = policy->getProbabilityOfWord(idsView, targetId);
        }
        if (got == NOT_A_PROBABILITY) {
            missing[record.order]++;
        } else if (got != record.probability) {
            mismatch[record.order]++;
        }
    }
    bool ok = true;
    for (int order = 1; order <= 4; order++) {
        ok = ok && missing[order] == 0 && mismatch[order] == 0;
    }
    std::cout << "status=" << (ok ? "ok" : "failed") << "\n"
              << "format_version=" << header->getFormatVersionNumber() << "\n"
              << "has_historical_info=" << (boolAttr("HAS_HISTORICAL_INFO") ? 1 : 0) << "\n"
              << "uses_forgetting_curve=" << (boolAttr("USES_FORGETTING_CURVE") ? 1 : 0) << "\n"
              << "unigrams=" << expected[1] << "\n"
              << "bigrams=" << expected[2] << "\n"
              << "trigrams=" << expected[3] << "\n"
              << "quadgrams=" << expected[4] << "\n";
    const char *names[5] = {"", "unigram", "bigram", "trigram", "quadgram"};
    for (int order = 1; order <= 4; order++) {
        std::cout << names[order] << "_missing=" << missing[order] << "\n"
                  << names[order] << "_mismatch=" << mismatch[order] << "\n";
    }
    return ok ? 0 : 4;
}

void usage() {
    std::cerr << "usage:\n"
              << "  futo_v4_bridge create <dict-dir> <locale> <records-file>\n"
              << "  futo_v4_bridge validate <dict-dir> <records-file>\n";
}

}  // namespace
}  // namespace latinime

int main(int argc, char **argv) {
    if (argc < 2) {
        latinime::usage();
        return 1;
    }
    const std::string command(argv[1]);
    if (command == "create" && argc == 5) {
        return latinime::createDictionary(argv[2], argv[3], argv[4]);
    }
    if (command == "validate" && argc == 4) {
        return latinime::validateDictionary(argv[2], argv[3]);
    }
    latinime::usage();
    return 1;
}
