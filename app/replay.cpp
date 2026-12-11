#include "replay.hpp"

#include "b01.hpp"
#include "b05.hpp"
#include "ebl/accessibility.hpp"
#include "ebl/world.hpp"

#include <charconv>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <limits>
#include <random>
#include <stdexcept>
#include <string>
#include <string_view>
#include <system_error>
#include <utility>

namespace {
namespace fs = std::filesystem;

ebl::World load_checkpoint(const fs::path& path) {
    if (!fs::is_regular_file(path)) {
        throw std::runtime_error("checkpoint must be a regular file");
    }
    std::ifstream input(path, std::ios::binary | std::ios::ate);
    const auto size = input.tellg();
    // Upper bound from the VM's 512 x 512 grid and 1024-word/instruction caps.
    constexpr std::streamoff max_size = 340 + 512LL * 512 * (24 + 96 + 64 + 3 * 4096);
    if (size < 0 || size > max_size) {
        throw std::runtime_error("cannot read checkpoint or size exceeds VM limits");
    }
    std::vector<std::uint8_t> bytes(static_cast<std::size_t>(size));
    input.seekg(0);
    if (!input.read(reinterpret_cast<char*>(bytes.data()), static_cast<std::streamsize>(bytes.size())) ||
        input.peek() != std::ifstream::traits_type::eof() || input.bad()) {
        throw std::runtime_error("checkpoint could not be read at its original length");
    }
    return ebl::World::restore(bytes);
}

class StagingFile {
public:
    explicit StagingFile(const fs::path& parent) {
        std::random_device random;
        for (int attempt = 0; attempt < 64; ++attempt) {
            directory_ = parent / (".ebl-checkpoint-" + std::to_string(random()) + "-" + std::to_string(random()));
            file_ = directory_ / "state";
            if (fs::create_directory(directory_)) {
                return;
            }
        }
        throw std::runtime_error("cannot reserve checkpoint staging directory");
    }

    StagingFile(const StagingFile&) = delete;
    StagingFile& operator=(const StagingFile&) = delete;

    ~StagingFile() {
        std::error_code ignored;
        fs::remove(file_, ignored);
        fs::remove(directory_, ignored);
    }

    const fs::path& file() const { return file_; }

private:
    fs::path directory_;
    fs::path file_;
};

void publish_checkpoint(const fs::path& path, const ebl::World& world) {
    const auto bytes = world.checkpoint();
    const StagingFile staging(path.parent_path());
    std::ofstream output(staging.file(), std::ios::binary);
    output.write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
    output.close();
    if (!output) {
        throw std::runtime_error("cannot finish writing checkpoint");
    }
    // A same-filesystem link publishes the completed file without replacing a prior checkpoint.
    fs::create_hard_link(staging.file(), path);
}

void metrics_header() {
    std::cout << "tick,live,births,deaths,division_attempts,activations,instructions,invalid_edits,"
                 "unaffordable_edits,initial,admitted,rejected,dissipated,stored\n";
}

void metrics(const ebl::World& world) {
    const auto& c = world.counters();
    const auto& l = world.ledger();
    const auto stored = world.stored_energy();
    auto energy = l.initial;
    ebl::checked_add(energy, l.admitted);
    if (l.dissipated > energy || stored != energy - l.dissipated ||
        (world.config().processing_enabled && !world.balanced())) {
        throw std::runtime_error("energy ledger failed at tick " + std::to_string(world.tick()));
    }
    std::cout << world.tick() << ',' << world.entities().size() << ',' << c.births << ',' << c.deaths
              << ',' << c.attempts << ',' << c.activations << ',' << c.instructions << ','
              << c.invalid_edits << ',' << c.unaffordable_edits << ',' << l.initial << ','
              << l.admitted << ',' << l.rejected << ',' << l.dissipated << ',' << stored << '\n';
}

void write_birth_genome(std::ostream& output, const ebl::Genome& genome) {
    constexpr std::string_view hex = "0123456789abcdef";
    output << ",\"genome\":\"";
    for (const auto& instruction : genome) {
        for (const auto byte : {static_cast<std::uint8_t>(instruction.op), instruction.a, instruction.b, instruction.c}) {
            output << hex[byte >> 4U] << hex[byte & 15U];
        }
    }
    output << '"';
}

void write_events(std::ostream& output, const std::vector<ebl::LifecycleEvent>& events,
                  const ebl::World& world, bool birth_genomes) {
    for (std::size_t i = 0; i < events.size(); ++i) {
        const auto& event = events[i];
        const char* type = event.kind == ebl::EventKind::birth ? "birth" :
                           event.kind == ebl::EventKind::death ? "death" : "block_insertion";
        output << "{\"schema\":1,\"tick\":" << world.tick() << ",\"sequence\":" << i
               << ",\"type\":\"" << type
               << "\",\"entity\":" << event.entity << ",\"parent\":" << event.parent
               << ",\"founder\":" << event.founder << ",\"cell\":" << event.cell;
        if (event.insertion) {
            const auto& edit = *event.insertion;
            const auto outcome = edit.outcome == ebl::DivisionOutcome::born ? "born" :
                                 edit.outcome == ebl::DivisionOutcome::invalid_length ? "invalid_length" :
                                 "unaffordable";
            output << ",\"policy\":\""
                   << (edit.policy == ebl::InsertionPolicy::duplication ? "duplication" : "random-block")
                   << "\",\"outcome\":\"" << outcome << "\",\"before\":" << edit.block.before
                   << ",\"length\":" << edit.block.length << ",\"gap\":" << edit.block.gap
                   << ",\"source\":" << edit.block.source << ",\"retained\":" << edit.block.retained
                   << ",\"final_length\":" << edit.final_length << ",\"paid\":" << edit.paid;
        }
        if (event.lifespan_expired) {
            output << ",\"cause\":\"lifespan\"";
        }
        if (birth_genomes && event.kind == ebl::EventKind::birth) {
            // Newborns join the activation roster on the next tick.
            write_birth_genome(output, world.entities().at(event.entity).genome);
        }
        output << "}\n";
    }
}

struct EventOptions {
    std::optional<fs::path> path;
    bool birth_genomes = false;
};

void advance(ebl::World& world, std::uint64_t ticks, const fs::path& out, const EventOptions& event_options) {
    if (fs::exists(fs::symlink_status(out))) {
        throw std::invalid_argument("output checkpoint already exists");
    }
    std::optional<StagingFile> event_stage;
    std::ofstream event_output;
    std::vector<ebl::LifecycleEvent> events;
    const auto& event_path = event_options.path;
    if (event_path) {
        if (fs::exists(fs::symlink_status(*event_path)) ||
            fs::absolute(*event_path).lexically_normal() == fs::absolute(out).lexically_normal()) {
            throw std::invalid_argument("event output must be a fresh path distinct from the checkpoint");
        }
        event_stage.emplace(event_path->parent_path());
        event_output.open(event_stage->file(), std::ios::binary);
        if (!event_output) {
            throw std::runtime_error("cannot open event output");
        }
    }
    metrics_header();
    for (std::uint64_t i = 0; i < ticks; ++i) {
        events.clear();
        world.step(event_stage ? &events : nullptr);
        metrics(world);
        if (event_stage) {
            write_events(event_output, events, world, event_options.birth_genomes);
        }
    }
    if (!std::cout.flush()) {
        throw std::runtime_error("cannot finish writing metrics");
    }
    if (event_stage) {
        event_output.close();
        if (!event_output) {
            throw std::runtime_error("cannot finish writing events");
        }
        fs::create_hard_link(event_stage->file(), *event_path);
    }
    publish_checkpoint(out, world);
}

std::uint64_t decimal(std::string_view text, const char* error) {
    std::uint64_t value{};
    const auto end = text.data() + text.size();
    const auto result = std::from_chars(text.data(), end, value);
    if (result.ec != std::errc{} || result.ptr != end) {
        throw std::invalid_argument(error);
    }
    return value;
}

std::uint64_t parse_ticks(std::string_view text) {
    constexpr auto error = "ticks must be a decimal integer in [0, 100000]";
    const auto value = decimal(text, error);
    if (value > 100'000) {
        throw std::invalid_argument(error);
    }
    return value;
}

ebl::FoodSchedule parse_food_schedule(std::string_view name) {
    using ebl::FoodSchedule;
    constexpr std::pair<std::string_view, FoodSchedule> schedules[]{
        {"mixed", FoodSchedule::mixed},
        {"yield-sham", FoodSchedule::yield_sham},
        {"mixed-5-11", FoodSchedule::mixed_5_11},
        {"yield-sham-5-11", FoodSchedule::yield_sham_5_11},
        {"direct-match-5-11", FoodSchedule::direct_match_5_11},
    };
    for (const auto& [label, schedule] : schedules) {
        if (name == label) {
            return schedule;
        }
    }
    throw std::invalid_argument("unknown food schedule");
}

EventOptions parse_events(int argc, char** argv, int next) {
    if (argc == next) {
        return {};
    }
    const bool birth_genomes = argc == next + 3 && std::string_view(argv[next + 2]) == "--birth-genomes";
    if ((argc != next + 2 && !birth_genomes) || std::string_view(argv[next]) != "--events") {
        throw std::invalid_argument("expected optional --events PATH [--birth-genomes]");
    }
    return {fs::path(argv[next + 1]), birth_genomes};
}

void probe(int argc, char** argv) {
    if (argc == 4 && std::string_view(argv[2]) == "--fixture") {
        const std::string_view name(argv[3]);
        if (name != "accessible" && name != "exhausted") {
            throw std::invalid_argument("unknown B01 fixture");
        }
        print_b01(ebl::b01::fixture_genome(name == "exhausted"), 0, 0);
        return;
    }
    if (argc != 6 || std::string_view(argv[2]) != "--checkpoint" ||
        std::string_view(argv[4]) != "--entity") {
        throw std::invalid_argument("expected b01-probe --checkpoint PATH --entity ID");
    }
    constexpr auto error = "expected a positive decimal entity ID";
    const auto id = decimal(argv[5], error);
    if (id == 0) {
        throw std::invalid_argument(error);
    }
    const auto world = load_checkpoint(argv[3]);
    if (world.config().processing_enabled) {
        throw std::invalid_argument("B01 probe requires a pre-processing checkpoint");
    }
    const auto found = world.entities().find(id);
    if (found == world.entities().end()) {
        throw std::invalid_argument("entity is absent from checkpoint");
    }
    print_b01(found->second.genome, world.tick(), id);
}

void population_probe(int argc, char** argv, bool endpoint) {
    const std::string_view draw_option = endpoint ? "--draws" : "--edits-per-operator";
    if (argc != 10 || std::string_view(argv[2]) != "--checkpoint" ||
        std::string_view(argv[4]) != "--entities" || std::string_view(argv[6]) != draw_option ||
        std::string_view(argv[8]) != "--seed") {
        throw std::invalid_argument("expected --checkpoint PATH --entities N " +
                                    std::string(draw_option) + " N --seed N");
    }
    const auto entities = decimal(argv[5], "expected an integer entity count");
    const auto edits = decimal(argv[7], "expected an integer edit count");
    const auto seed = decimal(argv[9], "expected an integer seed");
    if (entities == 0 || entities > 256 || edits == 0 || edits > 1024) {
        throw std::invalid_argument("expected entities in [1, 256] and draws in [1, 1024]");
    }
    const auto world = load_checkpoint(argv[3]);
    if (world.config().processing_enabled) {
        throw std::invalid_argument("B01 probe requires a pre-processing checkpoint");
    }
    auto print = endpoint ? print_b01_endpoint : print_population_b01;
    print(world, static_cast<std::uint32_t>(entities), static_cast<std::uint32_t>(edits), seed);
}

} // namespace

std::optional<int> replay_command(int argc, char** argv) {
    const std::string_view command(argv[1]);
    if (command == "checkpoint") {
        if (argc < 6 || std::string_view(argv[2]) != "--config" || std::string_view(argv[4]) != "--out") {
            throw std::invalid_argument("expected checkpoint --config PATH --out PATH");
        }
        const auto config = ebl::read_fixture_config(argv[3]);
        auto ticks = config.ticks;
        int next = 6;
        if (argc >= 8 && std::string_view(argv[6]) == "--ticks") {
            ticks = parse_ticks(argv[7]);
            next = 8;
        }
        auto founder = ebl::replication_founder(config.founder_program, config.founder_uptake_request);
        ebl::World world(config.world, config.seed, founder);
        advance(world, ticks, argv[5], parse_events(argc, argv, next));
    } else if (command == "resume") {
        if (argc < 8 || std::string_view(argv[2]) != "--checkpoint" ||
            std::string_view(argv[4]) != "--ticks" || std::string_view(argv[6]) != "--out") {
            throw std::invalid_argument("expected resume --checkpoint PATH --ticks N --out PATH");
        }
        const auto ticks = parse_ticks(argv[5]);
        auto world = load_checkpoint(argv[3]);
        int next = 8;
        if (argc >= 10 && std::string_view(argv[8]) == "--insertion-policy") {
            const std::string_view policy(argv[9]);
            if (policy != "random-block" && policy != "duplication") {
                throw std::invalid_argument("unknown insertion policy");
            }
            world.assign_insertion_policy(policy == "duplication" ? ebl::InsertionPolicy::duplication
                                                                : ebl::InsertionPolicy::random_block);
            next += 2;
        }
        if (argc >= next + 2 && std::string_view(argv[next]) == "--food-schedule") {
            world.assign_food_schedule(parse_food_schedule(argv[next + 1]));
            next += 2;
        }
        advance(world, ticks, argv[7], parse_events(argc, argv, next));
    } else if (command == "inspect") {
        if (argc != 4 || std::string_view(argv[2]) != "--checkpoint") {
            throw std::invalid_argument("expected inspect --checkpoint PATH");
        }
        const auto world = load_checkpoint(argv[3]);
        metrics_header();
        metrics(world);
    } else if (command == "b01-probe") {
        probe(argc, argv);
    } else if (command == "b01-population") {
        population_probe(argc, argv, false);
    } else if (command == "b01-endpoint") {
        population_probe(argc, argv, true);
    } else if (command == "b05-probe") {
        if ((argc != 8 && argc != 10) || std::string_view(argv[2]) != "--checkpoint" ||
            std::string_view(argv[4]) != "--entities" || std::string_view(argv[6]) != "--seed") {
            throw std::invalid_argument("expected b05-probe --checkpoint PATH --entities N --seed N [--uptake-cap N]");
        }
        const auto count = decimal(argv[5], "expected an integer entity count");
        if (count == 0 || count > 256) {
            throw std::invalid_argument("expected entities in [1, 256]");
        }
        const auto seed = decimal(argv[7], "expected an integer seed");
        std::optional<std::uint32_t> uptake_cap;
        if (argc == 10) {
            if (std::string_view(argv[8]) != "--uptake-cap") {
                throw std::invalid_argument("expected --uptake-cap N");
            }
            const auto value = decimal(argv[9], "expected a positive decimal uptake cap");
            if (value == 0 || value > std::numeric_limits<std::uint32_t>::max()) {
                throw std::invalid_argument("uptake cap must fit a positive uint32");
            }
            uptake_cap = static_cast<std::uint32_t>(value);
        }
        const auto world = load_checkpoint(argv[3]);
        print_b05(world, static_cast<std::uint32_t>(count), seed, uptake_cap);
    } else {
        return std::nullopt;
    }
    return 0;
}
