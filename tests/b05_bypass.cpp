#include "ebl/world.hpp"

#include <array>
#include <charconv>
#include <fstream>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>

namespace {

using ebl::FounderProgram;
using ebl::Genome;

constexpr std::uint64_t contest_ticks = 512;

void require(bool condition, const char* reason) {
    if (!condition) {
        throw std::runtime_error(reason);
    }
}

struct Programs {
    Genome processor = ebl::replication_founder(FounderProgram::shared_processor);
    Genome bypass = ebl::replication_founder(FounderProgram::shared_bypass);
    Genome mask = ebl::replication_founder(FounderProgram::shared_mask);
};

void raise_uptake_request(Programs& programs) {
    const ebl::Instr original{ebl::Op::li, 0, 0, 32};
    for (auto* genome : {&programs.processor, &programs.bypass, &programs.mask}) {
        require(genome->front() == original, "unexpected founder feeding request");
        genome->front().c = 48;
    }
}

void check_edit(const Programs& programs) {
    require(programs.processor.size() == programs.bypass.size() &&
            programs.processor.size() == programs.mask.size(), "bypass fixture changed genome length");
    unsigned switches = 0, recipes = 0;
    for (std::size_t index = 0; index < programs.processor.size(); ++index) {
        const auto& active = programs.processor[index];
        if (active != programs.bypass[index]) {
            const ebl::Instr off{ebl::Op::li, 5, 0, 0}, on{ebl::Op::li, 5, 0, 1};
            require(active == off && programs.bypass[index] == on, "bypass changed a non-gate word");
            ++switches;
        }
        auto expected_mask = active;
        if (active.op == ebl::Op::process) {
            expected_mask.op = ebl::Op::nop;
            ++recipes;
        }
        require(programs.mask[index] == expected_mask, "mask changed anything outside the recipes");
    }
    require(switches == 1 && recipes == 2, "fixture did not contain one gate and two recipes");
}

void isolated(std::string_view name, const Genome& genome, bool raw) {
    ebl::WorldConfig cfg;
    cfg.width = cfg.height = 4;
    cfg.quantum = cfg.founders = cfg.processing_enabled = 1;
    cfg.influx = raw ? 0 : 16;
    cfg.influx_r1 = raw ? 16 : 0;
    ebl::World world(cfg, 67000, genome);
    while (world.tick() < 512 && !world.entities().empty() && world.counters().births == 0) {
        world.step();
        require(world.balanced(), "isolated fixture energy ledger drifted");
    }
    const auto child = world.entities().find(2);
    const bool faithful = child != world.entities().end() && child->second.genome == genome;
    std::cout << name << ',' << (raw ? "raw" : "direct") << ',' << genome.size() << ',' << world.tick()
              << ',' << faithful << ',' << world.counters().instructions << ',' << world.ledger().dissipated
              << ',' << world.processing().stage_two_batches << ',' << world.processing().absorbed_r0 << '\n';
}

struct Condition {
    std::string_view name;
    std::uint32_t direct, raw;
    bool masked;
};
constexpr std::array conditions{
    Condition{"direct", 16, 0, false}, Condition{"mixed", 8, 8, false},
    Condition{"raw", 0, 16, false}, Condition{"direct-mask", 16, 0, true},
};

std::string_view action_name(ebl::FeedingAction action) {
    switch (action) {
        case ebl::FeedingAction::process_r1: return "process-r1";
        case ebl::FeedingAction::process_r2: return "process-r2";
        case ebl::FeedingAction::absorb: return "absorb";
    }
    throw std::logic_error("unknown feeding action");
}

ebl::World contest_world(const Programs& programs, std::uint64_t seed, bool swapped, Condition condition,
                         std::uint32_t uptake_cap) {
    ebl::WorldConfig cfg;
    cfg.width = cfg.height = 16;
    cfg.founders = 4;
    cfg.processing_enabled = 1;
    cfg.genome_maintenance_stride = 32;
    cfg.lifespan_ticks = 192;
    cfg.influx = condition.direct;
    cfg.influx_r1 = condition.raw;
    cfg.uptake_cap = uptake_cap;
    const auto& other = condition.masked ? programs.mask : programs.bypass;
    const std::array genomes{swapped ? other : programs.processor, swapped ? programs.processor : other,
                             swapped ? other : programs.processor, swapped ? programs.processor : other};
    return ebl::World(cfg, seed, std::span<const Genome>(genomes));
}

void contest(const Programs& programs, std::uint64_t seed, bool swapped, Condition condition,
             std::ostream* feeding_log = nullptr, std::uint32_t uptake_cap = 32) {
    auto world = contest_world(programs, seed, swapped, condition, uptake_cap);
    const auto& cfg = world.config();
    const auto& other = condition.masked ? programs.mask : programs.bypass;
    const auto is_processor = [swapped](ebl::EntityId id) { return ((id - 1) % 2 == 0) != swapped; };
    std::array<std::uint64_t, 2> births{}, descendant_births{}, live{}, lifespan_deaths{};
    std::vector<ebl::LifecycleEvent> events;
    std::vector<ebl::FeedingEvent> feeding;
    std::array<std::uint64_t, 3> observed{};
    for (std::uint64_t tick = 0; tick < contest_ticks; ++tick) {
        events.clear();
        feeding.clear();
        world.step(&events, feeding_log ? &feeding : nullptr);
        require(world.balanced(), "contest energy ledger drifted");
        for (const auto& event : feeding) {
            observed[static_cast<std::size_t>(event.action)] += event.amount;
            *feeding_log << seed << ',' << condition.name << ',' << swapped << ',' << world.tick() << ','
                         << event.entity << ',' << event.founder << ',' << action_name(event.action) << ','
                         << event.requested << ',' << event.input_stock << ',' << event.output_room << ','
                         << event.amount << '\n';
        }
        for (const auto& event : events) {
            const std::size_t group = is_processor(event.founder) ? 0 : 1;
            if (event.kind == ebl::EventKind::birth) {
                const auto& expected = group == 0 ? programs.processor : other;
                require(world.entities().at(event.entity).genome == expected, "mutation-off lineage changed code");
                ++births[group];
                descendant_births[group] += event.parent > cfg.founders;
            } else if (event.lifespan_expired) {
                ++lifespan_deaths[group];
            }
        }
    }
    for (const auto& [id, organism] : world.entities()) {
        ++live[is_processor(organism.founder) ? 0 : 1];
    }
    const auto& p = world.processing();
    if (feeding_log) {
        require(observed == std::array{p.absorbed_r0, p.stage_one_batches, p.stage_two_batches},
                "feeding trace differs from the material ledger");
    }
    std::cout << seed << ',' << condition.name << ',' << swapped << ',' << world.tick() << ','
              << births[0] << ',' << births[1] << ',' << descendant_births[0] << ',' << descendant_births[1] << ','
              << live[0] << ',' << live[1] << ',' << lifespan_deaths[0] << ',' << lifespan_deaths[1] << ','
              << p.admitted_r0 << ',' << p.rejected_r0 << ',' << p.admitted_r1 << ',' << p.rejected_r1 << ','
              << p.stage_two_batches << ',' << p.absorbed_r0 << ',' << world.counters().deaths << '\n';
}

void contest_header() {
    std::cout << "seed,food,swapped,ticks,processor_births,other_births,processor_descendant_births,"
                 "other_descendant_births,processor_live,other_live,processor_expiries,other_expiries,"
                 "admitted_r0,rejected_r0,admitted_r1,rejected_r1,stage_two_batches,absorbed_r0,deaths\n";
}

void run_panel(const Programs& programs, std::ostream* feeding_log = nullptr, std::uint32_t uptake_cap = 32) {
    std::string line;
    while (std::getline(std::cin, line)) {
        std::istringstream request(line);
        std::uint64_t seed;
        std::string name, opponent, extra;
        std::uint32_t direct, raw, swapped;
        require(static_cast<bool>(request >> seed >> name >> direct >> raw >> opponent >> swapped) &&
                !(request >> extra) && (opponent == "bypass" || opponent == "mask") && swapped <= 1,
                "expected panel row: seed label R0 R1 opponent orientation");
        contest(programs, seed, swapped != 0, {name, direct, raw, opponent == "mask"}, feeding_log, uptake_cap);
    }
    require(std::cin.eof(), "could not read panel schedule");
}

void trace_panel(const Programs& programs, const char* path, std::uint32_t uptake_cap = 32) {
    std::ofstream feeding_log;
    feeding_log.exceptions(std::ios::failbit | std::ios::badbit);
    feeding_log.open(path);
    feeding_log << "seed,food,swapped,tick,entity,founder,action,requested,input_stock,output_room,amount\n";
    contest_header();
    run_panel(programs, &feeding_log, uptake_cap);
    feeding_log.close();
}

void transition_anchor(Programs& programs, std::string_view seed_text, std::string_view opponent,
                       std::string_view placement) {
    std::uint64_t seed{};
    const auto end = seed_text.data() + seed_text.size();
    const auto parsed = std::from_chars(seed_text.data(), end, seed);
    require(parsed.ec == std::errc{} && parsed.ptr == end && (opponent == "bypass" || opponent == "mask") &&
            (placement == "0" || placement == "1"), "expected transition-anchor SEED {bypass|mask} {0|1}");
    raise_uptake_request(programs);
    check_edit(programs);
    auto world = contest_world(programs, seed, placement == "1", {"direct", 16, 0, opponent == "mask"}, 48);
    for (std::uint64_t tick = 0; tick < 128; ++tick) {
        world.step();
        require(world.balanced(), "transition anchor energy ledger drifted");
    }
    const auto bytes = world.checkpoint();
    std::cout.write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
    require(static_cast<bool>(std::cout.flush()), "could not write transition anchor");
}

} // namespace

int main(int argc, char** argv) {
    try {
        Programs programs;
        check_edit(programs);
        const std::string_view command = argc >= 2 ? argv[1] : "";
        if (command == "isolated" && argc == 2) {
            std::cout << "genotype,food,words,ticks,faithful_birth,instructions,dissipated,"
                         "stage_two_batches,absorbed_r0\n";
            for (bool raw : {false, true}) {
                isolated("processor", programs.processor, raw);
                isolated("bypass", programs.bypass, raw);
                isolated("mask", programs.mask, raw);
            }
        } else if (command == "contest" && argc == 2) {
            contest_header();
            for (std::uint64_t seed = 67001; seed <= 67004; ++seed) {
                for (const auto condition : conditions) {
                    contest(programs, seed, false, condition);
                    contest(programs, seed, true, condition);
                }
            }
        } else if (command == "panel" && argc == 2) {
            contest_header();
            run_panel(programs);
        } else if (command == "trace-panel" && argc == 3) {
            trace_panel(programs, argv[2]);
        } else if (command == "uptake-panel" && argc == 4) {
            const std::string_view cap = argv[2];
            require(cap == "32" || cap == "48", "uptake panel cap must be 32 or 48");
            raise_uptake_request(programs);
            check_edit(programs);
            trace_panel(programs, argv[3], cap == "32" ? 32U : 48U);
        } else if (command == "transition-anchor" && argc == 5) {
            transition_anchor(programs, argv[2], argv[3], argv[4]);
        } else {
            throw std::invalid_argument("expected isolated, contest, panel, trace-panel, uptake-panel, or transition-anchor");
        }
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 2;
    }
}
