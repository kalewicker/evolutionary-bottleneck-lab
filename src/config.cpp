#include "ebl/config.hpp"

#include <charconv>
#include <fstream>
#include <iterator>
#include <limits>
#include <map>
#include <set>
#include <stdexcept>
#include <string>
#include <string_view>

namespace ebl {

void validate(const WorldConfig& c) {
    if (c.width < 2 || c.height < 2 || c.width > 512 || c.height > 512 ||
        c.founders == 0 || c.founders > c.width * c.height) {
        throw std::invalid_argument("invalid grid or founder count");
    }
    if (c.quantum == 0 || c.quantum > 64 || c.max_genome < 4 || c.max_genome > 1024 ||
        c.max_memory_words < 16 || c.max_memory_words > 1024) {
        throw std::invalid_argument("invalid VM limit");
    }
    if (c.founder_energy == 0 || c.child_energy == 0 || c.founder_energy > c.energy_cap ||
        c.child_energy > c.energy_cap || c.resource_cap == 0 ||
        c.source_stride == 0 || c.source_stride > 512 || c.uptake_cap == 0) {
        throw std::invalid_argument("invalid energy or resource limit");
    }
    if (c.point_ppm > 1'000'000 || c.insert_ppm > 1'000'000 || c.delete_ppm > 1'000'000) {
        throw std::invalid_argument("mutation probability exceeds 1000000 ppm");
    }
    if (c.processing_enabled > 1 || (c.processing_enabled == 0 && c.influx_r1 != 0)) {
        throw std::invalid_argument("R1 influx requires processing_enabled=1");
    }
    if (c.genome_maintenance_stride > 1024 ||
        (c.genome_maintenance_stride != 0 && c.processing_enabled == 0)) {
        throw std::invalid_argument("genome maintenance requires processing and a stride at most 1024");
    }
    if (c.lifespan_ticks > 100'000 || (c.lifespan_ticks != 0 && c.processing_enabled == 0)) {
        throw std::invalid_argument("lifespan requires processing and at most 100000 ticks");
    }
}

namespace {

constexpr std::pair<const char*, std::uint32_t WorldConfig::*> fields[] = {
    std::pair{"width", &WorldConfig::width}, {"height", &WorldConfig::height},
    {"founders", &WorldConfig::founders}, {"quantum", &WorldConfig::quantum},
    {"max_genome", &WorldConfig::max_genome}, {"max_memory_words", &WorldConfig::max_memory_words},
    {"founder_energy", &WorldConfig::founder_energy}, {"child_energy", &WorldConfig::child_energy},
    {"energy_cap", &WorldConfig::energy_cap}, {"resource_cap", &WorldConfig::resource_cap},
    {"influx", &WorldConfig::influx}, {"source_stride", &WorldConfig::source_stride},
    {"uptake_cap", &WorldConfig::uptake_cap}, {"point_ppm", &WorldConfig::point_ppm},
    {"insert_ppm", &WorldConfig::insert_ppm}, {"delete_ppm", &WorldConfig::delete_ppm},
    {"processing_enabled", &WorldConfig::processing_enabled}, {"influx_r1", &WorldConfig::influx_r1},
    {"genome_maintenance_stride", &WorldConfig::genome_maintenance_stride},
    {"lifespan_ticks", &WorldConfig::lifespan_ticks},
};

std::string_view trim(std::string_view input) {
    const auto first = input.find_first_not_of(" \t\r");
    if (first == input.npos) {
        return {};
    }
    return input.substr(first, input.find_last_not_of(" \t\r") - first + 1);
}

} // namespace

FixtureConfig read_fixture_config(const std::filesystem::path& path) {
    std::ifstream input(path);
    if (!input) {
        throw std::runtime_error("cannot open fixture configuration: " + path.string());
    }
    FixtureConfig config;
    const std::map<std::string_view, std::uint32_t WorldConfig::*> world_fields(std::begin(fields), std::end(fields));
    std::set<std::string> seen;
    bool world = false;
    std::string line;
    std::size_t line_number = 0;
    while (std::getline(input, line)) {
        ++line_number;
        const auto fail = [&](const std::string& message) {
            throw std::runtime_error(path.string() + ":" + std::to_string(line_number) + ": " + message);
        };
        const auto content = trim(std::string_view(line).substr(0, line.find('#')));
        if (content.empty()) {
            continue;
        }
        if (content == "[world]" && !world) {
            world = true;
            continue;
        }
        const auto equals = content.find('=');
        if (equals == content.npos) {
            fail("expected a key and unsigned decimal integer");
        }
        const auto key = trim(content.substr(0, equals));
        const auto value = trim(content.substr(equals + 1));
        if (value.empty()) {
            fail("missing integer");
        }
        std::uint64_t number{};
        const auto end = value.data() + value.size();
        const auto result = std::from_chars(value.data(), end, number);
        if (result.ec != std::errc{} || result.ptr != end ||
            (value.size() > 1 && value.front() == '0')) {
            fail("invalid unsigned decimal integer");
        }
        if (!seen.insert((world ? "world." : "") + std::string(key)).second) {
            fail("duplicate key");
        }
        if (world) {
            const auto field = world_fields.find(key);
            if (field == world_fields.end() || number > std::numeric_limits<std::uint32_t>::max()) {
                fail("unknown world key or value out of range");
            }
            config.world.*(field->second) = static_cast<std::uint32_t>(number);
        } else if (key == "schema_version" && number == 1) {
            continue;
        } else if (key == "seed") {
            config.seed = number;
        } else if (key == "ticks") {
            config.ticks = number;
        } else if (key == "founder_program" && number >= 1 &&
                   number <= static_cast<std::uint64_t>(FounderProgram::shared_mask)) {
            config.founder_program = static_cast<FounderProgram>(number);
        } else if (key == "founder_uptake_request" && number > 0 && number <= std::numeric_limits<std::uint16_t>::max()) {
            config.founder_uptake_request = static_cast<std::uint16_t>(number);
        } else {
            fail("unknown key or unsupported schema version");
        }
    }
    if (input.bad() || !seen.contains("schema_version") || config.ticks == 0 || config.ticks > 100'000) {
        throw std::runtime_error("fixture requires schema_version=1, ticks in [1, 100000], and readable input");
    }
    validate(config.world);
    return config;
}

} // namespace ebl
