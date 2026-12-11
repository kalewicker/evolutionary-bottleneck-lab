#pragma once

#include "ebl/world.hpp"

void print_b05(const ebl::World& world, std::uint32_t sample_size, std::uint64_t seed,
               std::optional<std::uint32_t> uptake_cap = std::nullopt);
