#include "ebl/b05.hpp"

#include <set>

namespace ebl::b05 {
namespace {

WorldConfig arena(std::uint32_t maintenance, std::uint32_t uptake_cap, bool raw) {
    WorldConfig config;
    config.width = config.height = 4;
    config.founders = 1;
    config.max_genome = config.max_memory_words = 1024;
    config.processing_enabled = 1;
    config.genome_maintenance_stride = maintenance;
    config.uptake_cap = uptake_cap;
    config.influx = raw ? 0 : 16;
    config.influx_r1 = raw ? 16 : 0;
    return config;
}

Trial founder_uptake(const Genome& genome, std::uint64_t seed, std::uint32_t maintenance, std::uint32_t uptake_cap) {
    World world(arena(maintenance, uptake_cap, true), seed, genome);
    // A birth ends the founder-only observation. Newborns activate on the following tick.
    while (world.tick() < arena_horizon && world.counters().births == 0 &&
           !world.entities().empty() && world.processing().absorbed_r0 == 0) {
        world.step();
        if (!world.balanced()) {
            throw std::logic_error("B05 raw assay ledger failed");
        }
    }
    const auto& ledger = world.processing();
    return {world.tick(), ledger.stage_one_batches, ledger.stage_two_batches, ledger.absorbed_r0, 0};
}

std::uint64_t direct_grandchild(const Genome& genome, std::uint64_t seed, std::uint32_t maintenance,
                                std::uint32_t uptake_cap) {
    World world(arena(maintenance, uptake_cap, false), seed, genome);
    std::set<EntityId> children;
    std::vector<LifecycleEvent> events;
    while (world.tick() < arena_horizon && !world.entities().empty()) {
        events.clear();
        world.step(&events);
        if (!world.balanced()) {
            throw std::logic_error("B05 direct assay ledger failed");
        }
        for (const auto& event : events) {
            if (event.kind != EventKind::birth || world.entities().at(event.entity).genome != genome) {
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

Phenotype assess(const Genome& genome, std::uint32_t maintenance, std::uint32_t uptake_cap) {
    Phenotype result{};
    for (std::size_t i = 0; i < arena_seeds.size(); ++i) {
        const auto seed = arena_seeds[i];
        result[i] = founder_uptake(genome, seed, maintenance, uptake_cap);
        result[i].direct_grandchild_tick = direct_grandchild(genome, seed, maintenance, uptake_cap);
    }
    return result;
}

} // namespace ebl::b05
