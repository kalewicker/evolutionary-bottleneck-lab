#include "b05.hpp"

#include "ebl/accessibility.hpp"
#include "ebl/b05.hpp"

#include <iostream>

void print_b05(const ebl::World& world, std::uint32_t sample_size, std::uint64_t seed,
               std::optional<std::uint32_t> uptake_cap) {
    if (!world.config().processing_enabled) {
        throw std::invalid_argument("B05 probe requires a processing checkpoint");
    }
    auto sampling = ebl::Rng::derived(seed, ebl::Stream::probe_sample);
    const auto ids = ebl::b01::sample_entities(world, sample_size, sampling);
    const auto maintenance = world.config().genome_maintenance_stride;
    std::cout << "{\"schema\":1,\"assay\":\"b05-pathway-v1\",\"tick\":" << world.tick()
              << ",\"seed\":" << seed << ",\"requested\":" << sample_size
              << ",\"population\":" << world.entities().size() << ",\"maintenance_stride\":" << maintenance;
    if (uptake_cap) {
        std::cout << ",\"uptake_cap\":" << *uptake_cap;
    }
    std::cout << ",\"rows\":[";
    for (std::size_t i = 0; i < ids.size(); ++i) {
        if (i != 0) {
            std::cout << ',';
        }
        const auto id = ids[i];
        const auto& genome = world.entities().at(id).genome;
        const auto phenotype = ebl::b05::assess(genome, maintenance, uptake_cap.value_or(32));
        std::cout << "{\"entity\":" << id << ",\"genome_length\":" << genome.size() << ",\"trials\":[";
        for (std::size_t j = 0; j < phenotype.size(); ++j) {
            if (j != 0) {
                std::cout << ',';
            }
            const auto& trial = phenotype[j];
            std::cout << "{\"seed\":" << ebl::b05::arena_seeds[j] << ",\"raw_ticks\":" << trial.raw_ticks
                      << ",\"stage_one_batches\":" << trial.stage_one_batches
                      << ",\"stage_two_batches\":" << trial.stage_two_batches
                      << ",\"raw_derived_uptake\":" << trial.raw_derived_uptake
                      << ",\"direct_grandchild_tick\":" << trial.direct_grandchild_tick << '}';
        }
        std::cout << "]}";
    }
    std::cout << "]}\n";
    if (!std::cout) {
        throw std::runtime_error("cannot write B05 probe report");
    }
}
