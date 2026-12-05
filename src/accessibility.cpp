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

bool apply_unit_edit(Genome& genome, std::uint32_t max_genome, Rng& rng, SampledEdit& edit) {
    const auto size = static_cast<std::uint32_t>(genome.size());
    const auto kind = edit.kind;
    if ((kind == EditKind::insertion && size == max_genome) ||
        (kind == EditKind::deletion && size == 4)) {
        return false;
    }
    const auto site = rng.bounded(size + (kind == EditKind::insertion ? 1U : 0U));
    edit.site = site;
    switch (kind) {
        case EditKind::substitution:
            do {
                edit.word = random_instruction(rng);
            } while (*edit.word == genome[site]);
            genome[site] = *edit.word;
            break;
        case EditKind::insertion:
            edit.word = random_instruction(rng);
            genome.insert(genome.begin() + site, *edit.word);
            break;
        case EditKind::deletion:
            genome.erase(genome.begin() + site);
            break;
    }
    return true;
}

EndpointDraw endpoint_draw(const Genome& parent, const Genome& mutant, std::uint32_t attempts, bool valid) {
    return {attempts, static_cast<std::uint32_t>(mutant.size()), mutant != parent,
            valid ? std::optional{phenotype(mutant)} : std::nullopt};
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

SampledAssessment sample_edits(const Genome& parent, std::uint32_t per_operator, Rng& rng) {
    SampledAssessment result{phenotype(parent), {}};
    result.edits.reserve(3 * per_operator);
    for (const auto kind : {EditKind::substitution, EditKind::insertion, EditKind::deletion}) {
        for (std::uint32_t attempt = 0; attempt < per_operator; ++attempt) {
            SampledEdit edit{kind, {}, {}, {}};
            auto mutant = parent;
            if (apply_unit_edit(mutant, 1024, rng, edit)) {
                edit.phenotype = phenotype(mutant);
            }
            result.edits.push_back(std::move(edit));
        }
    }
    return result;
}

EndpointAssessment assess_endpoint(const Genome& parent, const WorldConfig& config,
                                   InsertionPolicy policy, std::uint32_t draws, Rng& common, Rng& native) {
    EndpointAssessment result{phenotype(parent), {}, {}};
    for (std::size_t index = 0; index < endpoint_depths.size(); ++index) {
        const auto depth = endpoint_depths[index];
        auto& bin = result.common[index];
        bin.reserve(draws);
        for (std::uint32_t n = 0; n < draws; ++n) {
            auto mutant = parent;
            bool valid = true;
            for (std::uint32_t step = 0; step < depth; ++step) {
                SampledEdit edit{static_cast<EditKind>(common.bounded(3)), {}, {}, {}};
                valid = apply_unit_edit(mutant, config.max_genome, common, edit) && valid;
            }
            bin.push_back(endpoint_draw(parent, mutant, depth, valid));
        }
    }
    result.native.reserve(draws);
    for (std::uint32_t n = 0; n < draws; ++n) {
        auto mutant = parent;
        const auto mutation = mutate_offspring(mutant, config, policy, native);
        const bool valid = mutant.size() >= 4 && mutant.size() <= config.max_genome;
        if (valid && mutant == parent) {
            result.native.push_back({mutation.attempts, static_cast<std::uint32_t>(mutant.size()), false,
                                     result.parent});
        } else {
            result.native.push_back(endpoint_draw(parent, mutant, mutation.attempts, valid));
        }
    }
    return result;
}

std::vector<EntityId> sample_entities(const World& world, std::uint32_t count, Rng& rng) {
    std::vector<EntityId> ids;
    ids.reserve(world.entities().size());
    for (const auto& entry : world.entities()) {
        ids.push_back(entry.first);
    }
    count = std::min(count, static_cast<std::uint32_t>(ids.size()));
    for (std::uint32_t i = 0; i < count; ++i) {
        const auto selected = i + rng.bounded(static_cast<std::uint32_t>(ids.size()) - i);
        std::swap(ids[i], ids[selected]);
    }
    ids.resize(count);
    return ids;
}

Genome fixture_genome(bool exhausted) {
    Genome genome{{Op::li, 4, 0, 1}, exhausted ? challenge_words[1] : challenge_words[0]};
    const auto founder = replication_founder();
    genome.insert(genome.end(), founder.begin(), founder.end());
    return genome;
}

} // namespace ebl::b01
