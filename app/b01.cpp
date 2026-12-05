#include "b01.hpp"

#include "ebl/accessibility.hpp"

#include <iostream>

namespace {

void word(const ebl::Instr& instr) {
    std::cout << '[' << static_cast<unsigned>(instr.op) << ',' << static_cast<unsigned>(instr.a)
              << ',' << static_cast<unsigned>(instr.b) << ',' << static_cast<unsigned>(instr.c) << ']';
}

void describe(const ebl::b01::Phenotype& phenotype) {
    std::cout << "{\"viable\":" << phenotype.viable() << ",\"uptake\":" << phenotype.uptake()
              << ",\"emission\":" << phenotype.emission() << ",\"trials\":[";
    for (std::size_t i = 0; i < phenotype.trials.size(); ++i) {
        if (i != 0) {
            std::cout << ',';
        }
        const auto& trial = phenotype.trials[i];
        std::cout << "{\"seed\":" << ebl::b01::arena_seeds[i] << ",\"ticks\":" << trial.ticks
                  << ",\"uptake_quanta\":" << trial.uptake << ",\"peak_signal\":" << trial.peak_signal
                  << ",\"grandchild_tick\":" << trial.grandchild_tick << '}';
    }
    std::cout << "]}";
}

void describe_parent(const ebl::Genome& genome, const ebl::b01::Phenotype& parent) {
    std::cout << ",\"parent_words\":[";
    for (std::size_t i = 0; i < genome.size(); ++i) {
        if (i != 0) {
            std::cout << ',';
        }
        word(genome[i]);
    }
    std::cout << "],\"parent\":";
    describe(parent);
}

struct Counts {
    unsigned viable{}, retained{}, gains{}, joint{};

    void record(const ebl::b01::Phenotype& parent, const ebl::b01::Phenotype& child) {
        const bool keeps = (!parent.uptake() || child.uptake()) && (!parent.emission() || child.emission());
        const bool gains_function = (!parent.uptake() && child.uptake()) ||
                                    (!parent.emission() && child.emission());
        viable += child.viable();
        retained += child.viable() && keeps;
        gains += child.viable() && gains_function;
        joint += child.viable() && keeps && gains_function;
    }

    void describe_summary(const ebl::b01::Phenotype& parent, std::size_t tested) const {
        const unsigned headroom = static_cast<unsigned>(!parent.uptake()) +
                                  static_cast<unsigned>(!parent.emission());
        const char* diagnosis = !parent.viable() ? "parent_nonviable" :
                                headroom == 0 ? "catalogue_exhausted" :
                                joint > 0 ? "accessible" : "no_retained_gain_observed";
        std::cout << ",\"summary\":{\"headroom\":" << headroom << ",\"tested\":" << tested
                  << ",\"viable\":" << viable << ",\"viable_retained\":" << retained
                  << ",\"viable_gain\":" << gains << ",\"viable_retained_gain\":" << joint
                  << ",\"diagnosis\":\"" << diagnosis << "\"}";
    }
};

const char* operation(ebl::b01::EditKind kind) {
    switch (kind) {
        case ebl::b01::EditKind::substitution: return "substitution";
        case ebl::b01::EditKind::insertion: return "insertion";
        case ebl::b01::EditKind::deletion: return "deletion";
    }
    throw std::logic_error("invalid probe edit operation");
}

void describe_edit(const ebl::b01::SampledEdit& edit) {
    std::cout << "{\"operation\":\"" << operation(edit.kind) << "\",\"site\":";
    if (edit.site) {
        std::cout << *edit.site;
    } else {
        std::cout << "null";
    }
    std::cout << ",\"word\":";
    if (edit.word) {
        word(*edit.word);
    } else {
        std::cout << "null";
    }
    std::cout << ",\"phenotype\":";
    if (edit.phenotype) {
        describe(*edit.phenotype);
    } else {
        std::cout << "null";
    }
    std::cout << '}';
}

void describe_draws(const std::vector<ebl::b01::EndpointDraw>& draws) {
    std::cout << '[';
    for (std::size_t i = 0; i < draws.size(); ++i) {
        if (i != 0) {
            std::cout << ',';
        }
        const auto& draw = draws[i];
        std::cout << "{\"edits\":" << draw.edits << ",\"final_length\":" << draw.final_length
                  << ",\"changed\":" << draw.changed << ",\"phenotype\":";
        if (draw.phenotype) {
            describe(*draw.phenotype);
        } else {
            std::cout << "null";
        }
        std::cout << '}';
    }
    std::cout << ']';
}

} // namespace

void print_b01(const ebl::Genome& genome, std::uint64_t source_tick, ebl::EntityId entity) {
    const auto report = ebl::b01::assess(genome);
    std::cout << std::boolalpha << "{\"schema\":1,\"catalogue\":\"b01-v1\","
                 "\"kernel\":\"explicit-words-v1\",\"source_tick\":" << source_tick
              << ",\"entity\":" << entity << ",\"arena_horizon\":" << ebl::b01::arena_horizon;
    describe_parent(genome, report.parent);
    std::cout << ",\"candidates\":[";
    Counts counts;
    for (std::size_t i = 0; i < report.candidates.size(); ++i) {
        const auto& candidate = report.candidates[i];
        counts.record(report.parent, candidate.phenotype);
        if (i != 0) {
            std::cout << ',';
        }
        std::cout << "{\"site\":" << candidate.site << ",\"replacement\":";
        word(candidate.replacement);
        std::cout << ",\"phenotype\":";
        describe(candidate.phenotype);
        std::cout << '}';
    }
    std::cout << ']';
    counts.describe_summary(report.parent, report.candidates.size());
    std::cout << "}\n";
}

void print_population_b01(const ebl::World& world, std::uint32_t count,
                          std::uint32_t per_operator, std::uint64_t seed) {
    auto selection = ebl::Rng::derived(seed, ebl::Stream::probe_sample);
    auto edits = ebl::Rng::derived(seed, ebl::Stream::probe_edits);
    const auto ids = ebl::b01::sample_entities(world, count, selection);
    std::cout << std::boolalpha << "{\"schema\":1,\"catalogue\":\"b01-v1\","
                 "\"kernel\":\"stratified-one-edit-v1\",\"source_tick\":" << world.tick()
              << ",\"live_entities\":" << world.entities().size() << ",\"seed\":" << seed
              << ",\"arena_horizon\":" << ebl::b01::arena_horizon << ",\"requested_entities\":" << count
              << ",\"per_operator\":" << per_operator << ",\"samples\":[";
    for (std::size_t index = 0; index < ids.size(); ++index) {
        if (index != 0) {
            std::cout << ',';
        }
        const auto id = ids[index];
        const auto& genome = world.entities().at(id).genome;
        const auto report = ebl::b01::sample_edits(genome, per_operator, edits);
        std::cout << "{\"entity\":" << id;
        describe_parent(genome, report.parent);
        std::cout << ",\"edits\":[";
        Counts counts;
        for (std::size_t i = 0; i < report.edits.size(); ++i) {
            const auto& edit = report.edits[i];
            if (i != 0) {
                std::cout << ',';
            }
            if (edit.phenotype) {
                counts.record(report.parent, *edit.phenotype);
            }
            describe_edit(edit);
        }
        std::cout << ']';
        counts.describe_summary(report.parent, report.edits.size());
        std::cout << '}';
    }
    std::cout << "]}\n";
}

void print_b01_endpoint(const ebl::World& world, std::uint32_t count,
                        std::uint32_t draws, std::uint64_t seed) {
    auto selection = ebl::Rng::derived(seed, ebl::Stream::probe_sample);
    auto common = ebl::Rng::derived(seed, ebl::Stream::endpoint_common);
    auto native = ebl::Rng::derived(seed, ebl::Stream::endpoint_native);
    const auto ids = ebl::b01::sample_entities(world, count, selection);
    const auto& config = world.config();
    std::cout << std::boolalpha << "{\"schema\":1,\"catalogue\":\"b01-v1\","
                 "\"common_kernel\":\"uniform-unit-edit-v1\",\"native_kernel\":\"birth-mutation-v1\","
                 "\"source_tick\":" << world.tick() << ",\"live_entities\":" << world.entities().size()
              << ",\"seed\":" << seed << ",\"requested_entities\":" << count << ",\"draws\":" << draws
              << ",\"arena_horizon\":" << ebl::b01::arena_horizon << ",\"max_genome\":" << config.max_genome
              << ",\"insertion_policy\":" << static_cast<unsigned>(world.insertion_policy())
              << ",\"mutation_ppm\":[" << config.point_ppm << ',' << config.insert_ppm << ','
              << config.delete_ppm << "],\"samples\":[";
    for (std::size_t i = 0; i < ids.size(); ++i) {
        if (i != 0) {
            std::cout << ',';
        }
        const auto& genome = world.entities().at(ids[i]).genome;
        const auto report = ebl::b01::assess_endpoint(genome, config, world.insertion_policy(), draws, common, native);
        std::cout << "{\"entity\":" << ids[i];
        describe_parent(genome, report.parent);
        std::cout << ",\"common\":[";
        for (std::size_t bin = 0; bin < report.common.size(); ++bin) {
            if (bin != 0) {
                std::cout << ',';
            }
            std::cout << "{\"k\":" << ebl::b01::endpoint_depths[bin] << ",\"draws\":";
            describe_draws(report.common[bin]);
            std::cout << '}';
        }
        std::cout << "],\"native\":";
        describe_draws(report.native);
        std::cout << '}';
    }
    std::cout << "]}\n";
    if (!std::cout) {
        throw std::runtime_error("cannot write B01 endpoint report");
    }
}
