#pragma once

#include "ebl/world.hpp"

void print_b01(const ebl::Genome& genome, std::uint64_t source_tick, ebl::EntityId entity);
void print_population_b01(const ebl::World& world, std::uint32_t count,
                          std::uint32_t per_operator, std::uint64_t seed);
void print_b01_endpoint(const ebl::World& world, std::uint32_t count,
                        std::uint32_t draws, std::uint64_t seed);
