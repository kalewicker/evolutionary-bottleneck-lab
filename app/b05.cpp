#include "b05.hpp"

#include "ebl/accessibility.hpp"

#include <array>
#include <iostream>
#include <set>

namespace {

constexpr std::array<std::uint64_t, 2> arena_seeds{62001, 62002};
constexpr std::uint64_t horizon = 256;

ebl::WorldConfig arena(std::uint32_t maintenance, bool raw) {
    ebl::WorldConfig config;
    config.width = config.height = 4;
    config.founders = 1;
    config.max_genome = config.max_memory_words = 1024;
    config.processing_enabled = 1;
    config.genome_maintenance_stride = maintenance;
    config.influx = raw ? 0 : 16;
    config.influx_r1 = raw ? 16 : 0;
    return config;
}

struct RawTrial {
    ebl::ProcessingLedger ledger;
    std::uint64_t tick;
};

RawTrial founder_uptake(const ebl::Genome& genome, std::uint64_t seed, std::uint32_t maintenance) {
    ebl::World world(arena(maintenance, true), seed, genome);
    // A birth ends the founder-only observation. Newborns activate on the following tick.
    while (world.tick() < horizon && world.counters().births == 0 &&
           !world.entities().empty() && world.processing().absorbed_r0 == 0) {
        world.step();
        if (!world.balanced()) {
            throw std::logic_error("B05 raw assay ledger failed");
        }
    }
    return {world.processing(), world.tick()};
}

std::uint64_t direct_grandchild(const ebl::Genome& genome, std::uint64_t seed, std::uint32_t maintenance) {
    ebl::World world(arena(maintenance, false), seed, genome);
    std::set<ebl::EntityId> children;
    std::vector<ebl::LifecycleEvent> events;
    while (world.tick() < horizon && !world.entities().empty()) {
        events.clear();
        world.step(&events);
        if (!world.balanced()) {
            throw std::logic_error("B05 direct assay ledger failed");
        }
        for (const auto& event : events) {
            if (event.kind != ebl::EventKind::birth || world.entities().at(event.entity).genome != genome) {
                continue;
            }
            if (event.parent == 1) {
                children.insert(event.entity);
            } else if (children.contains(event.parent)) {
                return world.tick();
            }
        }
    }
    return 0;
}

} // namespace

void print_b05(const ebl::World& world, std::uint32_t sample_size, std::uint64_t seed) {
    if (!world.config().processing_enabled) {
        throw std::invalid_argument("B05 probe requires a processing checkpoint");
    }
    auto sampling = ebl::Rng::derived(seed, ebl::Stream::probe_sample);
    const auto ids = ebl::b01::sample_entities(world, sample_size, sampling);
    const auto maintenance = world.config().genome_maintenance_stride;
    std::cout << "{\"schema\":1,\"assay\":\"b05-pathway-v1\",\"tick\":" << world.tick()
              << ",\"seed\":" << seed << ",\"requested\":" << sample_size
              << ",\"population\":" << world.entities().size() << ",\"maintenance_stride\":" << maintenance
              << ",\"rows\":[";
    for (std::size_t i = 0; i < ids.size(); ++i) {
        if (i != 0) {
            std::cout << ',';
        }
        const auto id = ids[i];
        const auto& genome = world.entities().at(id).genome;
        std::cout << "{\"entity\":" << id << ",\"genome_length\":" << genome.size() << ",\"trials\":[";
        for (std::size_t j = 0; j < arena_seeds.size(); ++j) {
            if (j != 0) {
                std::cout << ',';
            }
            const auto trial_seed = arena_seeds[j];
            const auto raw = founder_uptake(genome, trial_seed, maintenance);
            const auto direct = direct_grandchild(genome, trial_seed, maintenance);
            std::cout << "{\"seed\":" << trial_seed << ",\"raw_ticks\":" << raw.tick
                      << ",\"stage_one_batches\":" << raw.ledger.stage_one_batches
                      << ",\"stage_two_batches\":" << raw.ledger.stage_two_batches
                      << ",\"raw_derived_uptake\":" << raw.ledger.absorbed_r0
                      << ",\"direct_grandchild_tick\":" << direct << '}';
        }
        std::cout << "]}";
    }
    std::cout << "]}\n";
    if (!std::cout) {
        throw std::runtime_error("cannot write B05 probe report");
    }
}
