#include "ebl/world.hpp"

#include <array>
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

void contest(const Programs& programs, std::uint64_t seed, bool swapped, Condition condition) {
    ebl::WorldConfig cfg;
    cfg.width = cfg.height = 16;
    cfg.founders = 4;
    cfg.processing_enabled = 1;
    cfg.genome_maintenance_stride = 32;
    cfg.lifespan_ticks = 192;
    cfg.influx = condition.direct;
    cfg.influx_r1 = condition.raw;
    const auto& other = condition.masked ? programs.mask : programs.bypass;
    const auto is_processor = [swapped](ebl::EntityId id) { return ((id - 1) % 2 == 0) != swapped; };
    const std::array genomes{swapped ? other : programs.processor, swapped ? programs.processor : other,
                             swapped ? other : programs.processor, swapped ? programs.processor : other};
    ebl::World world(cfg, seed, std::span<const Genome>(genomes));
    std::array<std::uint64_t, 2> births{}, descendant_births{}, live{}, lifespan_deaths{};
    std::vector<ebl::LifecycleEvent> events;
    for (std::uint64_t tick = 0; tick < contest_ticks; ++tick) {
        events.clear();
        world.step(&events);
        require(world.balanced(), "contest energy ledger drifted");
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

void run_panel(const Programs& programs) {
    std::string line;
    while (std::getline(std::cin, line)) {
        std::istringstream request(line);
        std::uint64_t seed;
        std::string name, opponent, extra;
        std::uint32_t direct, raw, swapped;
        require(static_cast<bool>(request >> seed >> name >> direct >> raw >> opponent >> swapped) &&
                !(request >> extra) && (opponent == "bypass" || opponent == "mask") && swapped <= 1,
                "expected panel row: seed label R0 R1 opponent orientation");
        contest(programs, seed, swapped != 0, {name, direct, raw, opponent == "mask"});
    }
    require(std::cin.eof(), "could not read panel schedule");
}

} // namespace

int main(int argc, char** argv) {
    try {
        const Programs programs;
        check_edit(programs);
        const std::string_view command = argc == 2 ? argv[1] : "";
        if (command == "isolated") {
            std::cout << "genotype,food,words,ticks,faithful_birth,instructions,dissipated,"
                         "stage_two_batches,absorbed_r0\n";
            for (bool raw : {false, true}) {
                isolated("processor", programs.processor, raw);
                isolated("bypass", programs.bypass, raw);
                isolated("mask", programs.mask, raw);
            }
        } else if (command == "contest") {
            contest_header();
            for (std::uint64_t seed = 67001; seed <= 67004; ++seed) {
                for (const auto condition : conditions) {
                    contest(programs, seed, false, condition);
                    contest(programs, seed, true, condition);
                }
            }
        } else if (command == "panel") {
            contest_header();
            run_panel(programs);
        } else {
            throw std::invalid_argument("expected isolated, contest, or panel");
        }
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 2;
    }
}
