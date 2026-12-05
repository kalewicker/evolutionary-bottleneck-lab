#include "ebl/accessibility.hpp"

#include <algorithm>
#include <set>
#include <stdexcept>

namespace ebl::b01 {
namespace {

Trial assay(const Genome& genome, std::uint64_t seed) {
    WorldConfig config;
    config.width = config.height = 4;
    config.founders = 1;
    config.max_genome = 1024;
    config.max_memory_words = 1024;
    World world(config, seed, genome);

    Trial result;
    std::set<EntityId> faithful_children;
    std::vector<LifecycleEvent> events;
    bool first_birth = false;
    while (world.tick() < arena_horizon && !world.entities().empty() && result.grandchild_tick == 0) {
        events.clear();
        world.step(&events);
        if (!world.balanced()) {
            throw std::logic_error("B01 arena energy ledger failed");
        }
        if (!first_birth) {
            std::uint64_t food = 0;
            for (const auto& cell : world.cells()) {
                food += cell.food;
                result.peak_signal = std::max(result.peak_signal, cell.signal);
            }
            // Until the first birth, only the assayed founder can remove food or emit.
            // A newborn does not activate on its birth tick.
            result.uptake = world.ledger().admitted - food;
        }
        for (const auto& event : events) {
            if (event.kind != EventKind::birth) {
                continue;
            }
            first_birth = true;
            if (world.entities().at(event.entity).genome != genome) {
                continue;
            }
            if (event.parent == 1) {
                faithful_children.insert(event.entity);
            } else if (faithful_children.contains(event.parent)) {
                result.grandchild_tick = world.tick();
            }
        }
    }
    result.ticks = world.tick();
    return result;
}

Phenotype phenotype(const Genome& genome) {
    Phenotype result{};
    for (std::size_t i = 0; i < arena_seeds.size(); ++i) {
        result.trials[i] = assay(genome, arena_seeds[i]);
    }
    return result;
}

} // namespace

bool Phenotype::viable() const {
    return std::ranges::all_of(trials, [](const Trial& t) { return t.grandchild_tick > 0; });
}

bool Phenotype::uptake() const {
    return std::ranges::all_of(trials, [](const Trial& t) { return t.uptake > 0; });
}

bool Phenotype::emission() const {
    return std::ranges::all_of(trials, [](const Trial& t) { return t.peak_signal > 0; });
}

Assessment assess(const Genome& parent) {
    Assessment result{phenotype(parent), {}};
    auto mutant = parent;
    for (std::size_t site = 0; site < parent.size(); ++site) {
        for (const auto word : challenge_words) {
            if (word != parent[site]) {
                mutant[site] = word;
                result.candidates.push_back({site, word, phenotype(mutant)});
            }
        }
        mutant[site] = parent[site];
    }
    return result;
}

Genome fixture_genome(bool exhausted) {
    Genome genome{{Op::li, 4, 0, 1}, exhausted ? challenge_words[1] : challenge_words[0]};
    const auto founder = replication_founder();
    genome.insert(genome.end(), founder.begin(), founder.end());
    return genome;
}

} // namespace ebl::b01
