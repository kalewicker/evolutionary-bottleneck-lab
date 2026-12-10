#pragma once

#include "ebl/world.hpp"

namespace ebl::b05 {

inline constexpr std::array<std::uint64_t, 2> arena_seeds{62001, 62002};
inline constexpr std::uint64_t arena_horizon = 256;

struct Trial {
    std::uint64_t raw_ticks{}, stage_one_batches{}, stage_two_batches{}, raw_derived_uptake{}, direct_grandchild_tick{};
};

using Phenotype = std::array<Trial, arena_seeds.size()>;

Phenotype assess(const Genome& genome, std::uint32_t maintenance, std::uint32_t uptake_cap = 32);

} // namespace ebl::b05
