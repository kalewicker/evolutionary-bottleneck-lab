#pragma once

#include "ebl/world.hpp"

namespace ebl::b01 {

inline constexpr std::array<std::uint64_t, 2> arena_seeds{51001, 51002};
inline constexpr std::uint64_t arena_horizon = 256;
inline constexpr std::array challenge_words{
    Instr{Op::nop}, Instr{Op::emit, 4, 1, 0}, Instr{Op::jmp},
};

struct Trial {
    std::uint64_t uptake{};
    std::uint32_t peak_signal{};
    std::uint64_t grandchild_tick{}; // Zero denotes no faithful grandchild.
    std::uint64_t ticks{};
};

struct Phenotype {
    std::array<Trial, arena_seeds.size()> trials;
    bool viable() const;
    bool uptake() const;
    bool emission() const;
};

struct Candidate {
    std::size_t site;
    Instr replacement;
    Phenotype phenotype;
};

struct Assessment {
    Phenotype parent;
    std::vector<Candidate> candidates;
};

Assessment assess(const Genome& parent);
Genome fixture_genome(bool exhausted);

} // namespace ebl::b01
