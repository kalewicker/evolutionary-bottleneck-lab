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

} // namespace

void print_b01(const ebl::Genome& genome, std::uint64_t source_tick, ebl::EntityId entity) {
    const auto report = ebl::b01::assess(genome);
    const bool uptake = report.parent.uptake();
    const bool emission = report.parent.emission();
    const unsigned headroom = static_cast<unsigned>(!uptake) + static_cast<unsigned>(!emission);
    std::cout << std::boolalpha << "{\"schema\":1,\"catalogue\":\"b01-v1\","
                 "\"kernel\":\"explicit-words-v1\",\"source_tick\":" << source_tick
              << ",\"entity\":" << entity << ",\"arena_horizon\":" << ebl::b01::arena_horizon
              << ",\"parent_words\":[";
    for (std::size_t i = 0; i < genome.size(); ++i) {
        if (i != 0) {
            std::cout << ',';
        }
        word(genome[i]);
    }
    std::cout << "],\"parent\":";
    describe(report.parent);
    std::cout << ",\"candidates\":[";
    unsigned viable = 0, retained = 0, gains = 0, joint = 0;
    for (std::size_t i = 0; i < report.candidates.size(); ++i) {
        const auto& candidate = report.candidates[i];
        const auto& observed = candidate.phenotype;
        const bool keeps = (!uptake || observed.uptake()) && (!emission || observed.emission());
        const bool gains_function = (!uptake && observed.uptake()) || (!emission && observed.emission());
        viable += observed.viable();
        retained += observed.viable() && keeps;
        gains += observed.viable() && gains_function;
        joint += observed.viable() && keeps && gains_function;
        if (i != 0) {
            std::cout << ',';
        }
        std::cout << "{\"site\":" << candidate.site << ",\"replacement\":";
        word(candidate.replacement);
        std::cout << ",\"phenotype\":";
        describe(observed);
        std::cout << '}';
    }
    const char* diagnosis = !report.parent.viable() ? "parent_nonviable" :
                            headroom == 0 ? "catalogue_exhausted" :
                            joint > 0 ? "accessible" : "no_retained_gain_observed";
    std::cout << "],\"summary\":{\"headroom\":" << headroom
              << ",\"tested\":" << report.candidates.size() << ",\"viable\":" << viable
              << ",\"viable_retained\":" << retained << ",\"viable_gain\":" << gains
              << ",\"viable_retained_gain\":" << joint << ",\"diagnosis\":\"" << diagnosis << "\"}}\n";
}
