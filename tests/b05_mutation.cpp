#include "ebl/b05.hpp"

#include <iostream>
#include <string>
#include <string_view>
#include <unordered_map>

namespace {

constexpr std::uint32_t maintenance = 32;
constexpr std::uint16_t uptake = 48;
constexpr std::uint32_t draws_per_seed = 8192;
constexpr std::size_t gate_site = 19;
constexpr std::array<std::uint16_t, 4> gate_immediates{1, 255, 256, 65535};

std::string encode(const ebl::Genome& genome) {
    constexpr std::string_view digits = "0123456789abcdef";
    std::string hex;
    hex.reserve(genome.size() * 8);
    for (const auto& word : genome) {
        for (const auto byte : {static_cast<std::uint8_t>(word.op), word.a, word.b, word.c}) {
            hex += digits[byte >> 4U];
            hex += digits[byte & 15U];
        }
    }
    return hex;
}

class Observations {
public:
    void record(std::string_view kind, std::uint64_t seed, std::size_t slot, std::uint32_t attempts,
                const ebl::Genome& genome) {
        auto encoded = encode(genome);
        auto [found, inserted] = phenotypes_.try_emplace(encoded);
        if (inserted) {
            found->second = ebl::b05::assess(genome, maintenance, uptake);
        }
        std::cout << kind << ',' << seed << ',' << slot << ',' << attempts << ',' << encoded;
        for (const auto& trial : found->second) {
            std::cout << ',' << trial.raw_ticks << ',' << trial.stage_one_batches << ',' << trial.stage_two_batches
                      << ',' << trial.raw_derived_uptake << ',' << trial.direct_grandchild_tick;
        }
        std::cout << '\n';
    }

private:
    std::unordered_map<std::string, ebl::b05::Phenotype> phenotypes_;
};

void run() {
    using ebl::FounderProgram;
    using ebl::Op;
    const auto parent = ebl::replication_founder(FounderProgram::shared_processor, uptake);
    if (parent.size() != 25 || parent[gate_site] != ebl::Instr{Op::li, 5, 0, 0} ||
        parent[gate_site + 1] != ebl::Instr{Op::jnz, 5, 0, 3}) {
        throw std::logic_error("unexpected B05 parent gate");
    }
    std::cout << "kind,seed,slot,attempts,genome";
    for (const auto seed : ebl::b05::arena_seeds) {
        std::cout << ",raw_ticks_" << seed << ",stage_one_batches_" << seed << ",stage_two_batches_" << seed
                  << ",raw_derived_uptake_" << seed << ",direct_grandchild_tick_" << seed;
    }
    std::cout << '\n';

    Observations observations;
    observations.record("processor", 0, 0, 0, parent);
    observations.record("bypass", 0, 0, 0, ebl::replication_founder(FounderProgram::shared_bypass, uptake));
    observations.record("mask", 0, 0, 0, ebl::replication_founder(FounderProgram::shared_mask, uptake));
    for (std::size_t site = 0; site < parent.size(); ++site) {
        auto genome = parent;
        genome.erase(genome.begin() + static_cast<std::ptrdiff_t>(site));
        observations.record("deletion", 0, site, 1, genome);
    }
    std::size_t slot = 0;
    for (std::uint16_t reg = 5; reg < 256; reg += 8) {
        for (const auto nonzero : gate_immediates) {
            auto genome = parent;
            genome[gate_site] = {Op::li, static_cast<std::uint8_t>(reg), static_cast<std::uint8_t>(nonzero >> 8U),
                                 static_cast<std::uint8_t>(nonzero)};
            observations.record("gate-replacement", 0, slot++, 1, genome);
        }
    }

    ebl::WorldConfig config;
    config.processing_enabled = 1;
    config.point_ppm = 5000;
    config.insert_ppm = config.delete_ppm = 50000;
    for (std::uint64_t seed = 72001; seed <= 72004; ++seed) {
        auto rng = ebl::Rng::derived(seed, ebl::Stream::mutation);
        for (std::uint32_t draw = 0; draw < draws_per_seed; ++draw) {
            auto genome = parent;
            const auto mutation = ebl::mutate_offspring(genome, config, ebl::InsertionPolicy::ordinary, rng);
            observations.record("native", seed, draw, mutation.attempts, genome);
        }
    }
    if (!std::cout.flush()) {
        throw std::runtime_error("cannot finish B05 mutation output");
    }
}

} // namespace

int main() {
    try {
        run();
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
