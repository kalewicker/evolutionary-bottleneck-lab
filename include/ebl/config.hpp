#pragma once

#include <cstdint>
#include <filesystem>

namespace ebl {

enum class FounderProgram : std::uint8_t {
    original = 1, foraging = 2, processor = 3, processing_sham = 4,
    shared_processor = 5, shared_bypass = 6, shared_mask = 7
};

struct WorldConfig {
    std::uint32_t width = 32;
    std::uint32_t height = 32;
    std::uint32_t founders = 4;
    std::uint32_t quantum = 4;
    std::uint32_t max_genome = 256;
    std::uint32_t max_memory_words = 256;
    std::uint32_t founder_energy = 128;
    std::uint32_t child_energy = 128;
    std::uint32_t energy_cap = 1024;
    std::uint32_t resource_cap = 256;
    std::uint32_t influx = 16;
    std::uint32_t source_stride = 1;
    std::uint32_t uptake_cap = 32;
    std::uint32_t point_ppm = 0;
    std::uint32_t insert_ppm = 0;
    std::uint32_t delete_ppm = 0;
    std::uint32_t processing_enabled = 0;
    std::uint32_t influx_r1 = 0;
    std::uint32_t genome_maintenance_stride = 0;
    std::uint32_t lifespan_ticks = 0;
    bool operator==(const WorldConfig&) const = default;
};

struct FixtureConfig {
    std::uint64_t seed = 1;
    std::uint64_t ticks = 256;
    FounderProgram founder_program = FounderProgram::original;
    WorldConfig world;
    std::uint16_t founder_uptake_request = 32;
};

void validate(const WorldConfig& config);
FixtureConfig read_fixture_config(const std::filesystem::path& path);

} // namespace ebl
