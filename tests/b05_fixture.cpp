#include "ebl/world.hpp"

#include <array>
#include <iostream>
#include <stdexcept>

namespace {

using ebl::Op;

void require(bool condition, const char* reason) {
    if (!condition) {
        throw std::runtime_error(reason);
    }
}

void recipe_controls() {
    ebl::WorldConfig config;
    config.width = config.height = 2;
    config.founders = config.quantum = config.processing_enabled = 1;
    config.influx = 0;
    config.influx_r1 = 64;
    config.resource_cap = 64;
    const ebl::Genome program{
        {Op::li, 0, 0, 255}, {Op::li, 3, 0, 1},
        {Op::process, 0, 0, 1}, {Op::process, 3, 0, 2}, {Op::absorb, 0, 3},
        {Op::li, 2, 0, 2}, {Op::absorb, 0, 2}, {Op::absorb, 0, 1},
        {Op::sense, 5, 0, 5}, {Op::sense, 6, 0, 6},
    };
    ebl::World world(config, 1, program);
    const auto cell = world.entities().at(1).cell;
    const auto step = [&](unsigned count) {
        for (unsigned i = 0; i < count; ++i) {
            world.step();
            require(world.balanced(), "processing fixture lost latent energy");
        }
    };
    step(3);
    require(world.cells()[cell].r1 == 0 && world.cells()[cell].r2 == 48 &&
            world.processing().stage_one_batches == 16, "stage one exceeded batch cap or changed stoichiometry");
    step(1);
    require(world.cells()[cell].r2 == 45 && world.cells()[cell].food == 2 &&
            world.processing().stage_two_batches == 1, "stage two ignored requested batch count");
    step(1);
    require(world.entities().at(1).registers[7] == 0 && world.processing().absorbed_r0 == 0 &&
            world.cells()[cell].r1 == 64, "ABSORB accepted raw R1");
    step(2);
    require(world.entities().at(1).registers[7] == 0 && world.processing().absorbed_r0 == 0 &&
            world.cells()[cell].r2 == 45, "ABSORB accepted intermediate R2");
    step(1);
    require(world.processing().absorbed_r0 == 2 && world.cells()[cell].food == 0 &&
            world.entities().at(1).registers[7] == 1, "converted R0 was unavailable to ABSORB");
    step(2);
    require(world.entities().at(1).registers[5] == 64 && world.entities().at(1).registers[6] == 45,
            "raw and intermediate channels were not observable locally");

    config.resource_cap = config.influx = config.influx_r1 = 4;
    const ebl::Genome capped{
        {Op::li, 0, 0, 255}, {Op::process, 0, 0, 1}, {Op::process, 0, 0, 1},
        {Op::process, 0, 0, 2}, {Op::process, 0, 0, 99},
    };
    ebl::World limited(config, 1, capped);
    const auto local = limited.entities().at(1).cell;
    for (int i = 0; i < 2; ++i) {
        limited.step();
    }
    require(limited.entities().at(1).registers[7] == 1 && limited.cells()[local].r2 == 3,
            "full batch failed despite available input and output space");
    for (int i = 0; i < 3; ++i) {
        limited.step();
        require(limited.entities().at(1).registers[7] == 0 && limited.balanced() &&
                limited.cells()[local].r1 == 4 && limited.cells()[local].r2 == 3 &&
                limited.cells()[local].food == 4 &&
                limited.processing().stage_one_batches == 1 && limited.processing().stage_two_batches == 0,
                "failed conversion changed inventory");
    }

    config.influx = config.influx_r1 = 0;
    ebl::World empty(config, 1, capped);
    empty.step();
    empty.step();
    require(empty.entities().at(1).registers[7] == 0 && empty.processing().stage_one_batches == 0 &&
            empty.balanced(), "conversion succeeded without input");
}

void lifespan_control() {
    ebl::WorldConfig config;
    config.width = config.height = 2;
    config.founders = config.processing_enabled = 1;
    config.influx = 0;
    config.lifespan_ticks = 2;
    const ebl::Genome program(4, {Op::nop});
    ebl::World source(config, 10, program);
    std::vector<ebl::LifecycleEvent> events;
    source.step(&events);
    source.step(&events);
    require(events.empty() && source.entities().size() == 1 && source.counters().activations == 2,
            "lifespan expired before the registered number of active ticks");

    const auto saved = source.checkpoint();
    auto resumed = ebl::World::restore(saved);
    require(resumed.checkpoint() == saved && resumed.config().lifespan_ticks == 2,
            "lifespan did not persist through checkpoint");
    resumed.step(&events);
    source.step();
    require(events.size() == 1 && events[0].kind == ebl::EventKind::death && events[0].lifespan_expired &&
            events[0].entity == 1 && resumed.counters().activations == 2 && resumed.counters().deaths == 1 &&
            resumed.cells()[events[0].cell].occupant == 0 && resumed.tick() == 3 && resumed.balanced() &&
            resumed.ledger().dissipated == 128 && resumed.checkpoint() == source.checkpoint(),
            "expiry timing, cell release or residual energy accounting disagrees");
}

struct Contest {
    std::uint64_t enabled_births{}, masked_births{}, enabled_descendant_births{}, masked_descendant_births{};
    std::uint64_t enabled_alive{}, masked_alive{};
};

Contest compete(std::uint64_t seed, bool swap, std::uint32_t direct, std::uint32_t raw) {
    const auto mode = raw ? "processed" : direct == 8 ? "direct-yield" : "direct-potential";
    ebl::WorldConfig config;
    config.width = config.height = 16;
    config.founders = 4;
    config.processing_enabled = 1;
    config.influx = direct;
    config.influx_r1 = raw;
    const auto processor = ebl::replication_founder(ebl::FounderProgram::processor);
    const auto masked = ebl::replication_founder(ebl::FounderProgram::processing_sham);
    require(processor.size() == masked.size(), "processing mask changed genome length");
    for (std::size_t i = 0; i < processor.size(); ++i) {
        auto expected = processor[i];
        if (expected.op == Op::process) {
            expected.op = Op::nop;
        }
        require(expected == masked[i], "processing mask changed a non-PROCESS instruction");
    }
    const auto enabled = [swap](ebl::EntityId founder) { return ((founder - 1) % 2 == 0) != swap; };
    const std::array genomes{swap ? masked : processor, swap ? processor : masked,
                             swap ? masked : processor, swap ? processor : masked};
    ebl::World world(config, seed, std::span<const ebl::Genome>(genomes));
    Contest score;
    std::vector<ebl::LifecycleEvent> events;
    for (int tick = 0; tick < 256; ++tick) {
        events.clear();
        world.step(&events);
        require(world.balanced(), "contest failed energy or material balance");
        for (const auto& event : events) {
            if (event.kind != ebl::EventKind::birth) {
                continue;
            }
            if (enabled(event.founder)) {
                ++score.enabled_births;
                score.enabled_descendant_births += event.parent > config.founders;
            } else {
                ++score.masked_births;
                score.masked_descendant_births += event.parent > config.founders;
            }
        }
    }
    std::uint64_t r0 = 0, r1 = 0, r2 = 0, organism_energy = 0;
    for (const auto& cell : world.cells()) {
        r0 += cell.food;
        r1 += cell.r1;
        r2 += cell.r2;
    }
    for (const auto& [id, organism] : world.entities()) {
        if (enabled(organism.founder)) {
            ++score.enabled_alive;
        } else {
            ++score.masked_alive;
        }
        organism_energy += organism.energy;
    }
    const auto& p = world.processing();
    require(ebl::World::restore(world.checkpoint()).checkpoint() == world.checkpoint(),
            "processing checkpoint round trip lost state");
    std::cout << seed << ',' << mode << ',' << swap << ',' << world.tick() << ','
              << score.enabled_births << ',' << score.masked_births << ','
              << score.enabled_descendant_births << ',' << score.masked_descendant_births << ','
              << score.enabled_alive << ',' << score.masked_alive << ','
              << p.admitted_r0 << ',' << p.rejected_r0 << ',' << p.admitted_r1 << ',' << p.rejected_r1 << ','
              << p.stage_one_batches << ',' << p.stage_two_batches << ',' << p.absorbed_r0 << ','
              << r0 << ',' << r1 << ',' << r2 << ',' << organism_energy << ','
              << world.ledger().initial << ',' << world.ledger().dissipated << '\n';
    return score;
}

} // namespace

int main() {
    try {
        recipe_controls();
        lifespan_control();
        std::cout << "seed,mode,swap,ticks,enabled_births,masked_births,enabled_descendant_births,"
                     "masked_descendant_births,enabled_alive,masked_alive,admitted_r0,rejected_r0,"
                     "admitted_r1,rejected_r1,stage_one_batches,stage_two_batches,absorbed_r0,"
                     "stored_r0,stored_r1,stored_r2,organism_energy,initial,dissipated\n";
        bool passed = true;
        for (std::uint64_t seed = 61001; seed <= 61004; ++seed) {
            for (const auto [direct, raw] : {std::pair{0U, 16U}, {8U, 0U}, {16U, 0U}}) {
                const auto forward = compete(seed, false, direct, raw);
                const auto reverse = compete(seed, true, direct, raw);
                if (raw != 0) {
                    for (const auto result : {forward, reverse}) {
                        passed &= result.enabled_descendant_births > 0 && result.enabled_alive > 0 &&
                                  result.enabled_births > result.masked_births;
                    }
                } else {
                    passed &= forward.enabled_births == reverse.masked_births &&
                              forward.masked_births == reverse.enabled_births &&
                              forward.enabled_births > 0 && forward.masked_births > 0;
                }
            }
        }
        return passed ? 0 : 1;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 2;
    }
}
