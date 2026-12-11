#include "ebl/config.hpp"
#include "ebl/world.hpp"
#include "replay.hpp"

#include <iostream>
#include <stdexcept>
#include <string>
#include <string_view>

namespace {

void usage(std::ostream& output) {
    output << "Usage: ebl {validate|fixture|calibrate} --config PATH\n";
    output << "       ebl checkpoint --config PATH --out PATH [--ticks N] [--events PATH [--birth-genomes]]\n"
              "       ebl resume --checkpoint PATH --ticks N --out PATH"
              " [--insertion-policy {random-block|duplication}] [--food-schedule NAME] [--events PATH [--birth-genomes]]\n"
              "           Food schedules: mixed, yield-sham, mixed-5-11, yield-sham-5-11, direct-match-5-11\n"
              "       ebl inspect --checkpoint PATH\n"
              "       ebl b01-probe --fixture {accessible|exhausted}\n"
              "       ebl b01-probe --checkpoint PATH --entity ID\n"
              "       ebl b01-population --checkpoint PATH --entities N --edits-per-operator N --seed N\n"
              "       ebl b01-endpoint --checkpoint PATH --entities N --draws N --seed N\n"
              "       ebl b05-probe --checkpoint PATH --entities N --seed N [--uptake-cap N]\n";
}

int run_world(const ebl::FixtureConfig& config, const ebl::Genome& founder, bool calibrate) {
    ebl::World world(config.world, config.seed, founder);
    auto multigeneration_birth = false;
    std::uint64_t births_before_late_window = 0;
    std::uint64_t peak_live = world.entities().size();
    std::uint64_t extinction_tick = 0;
    const auto late_window_start = config.ticks - (config.ticks + 3) / 4;
    for (std::uint64_t i = 0; i < config.ticks; ++i) {
        if (i == late_window_start) {
            births_before_late_window = world.counters().births;
        }
        world.step();
        if (!world.balanced()) {
            throw std::logic_error("energy ledger failed at tick " + std::to_string(world.tick()));
        }
        if (world.entities().size() > peak_live) {
            peak_live = world.entities().size();
        }
        if (extinction_tick == 0 && world.entities().empty()) {
            extinction_tick = world.tick();
        }
        if (!multigeneration_birth) {
            for (const auto& [id, organism] : world.entities()) {
                if (organism.parent > config.world.founders) {
                    multigeneration_birth = true;
                    break;
                }
            }
        }
    }
    const auto& counts = world.counters();
    const auto& ledger = world.ledger();
    const bool passed = multigeneration_birth && !world.entities().empty();

    if (calibrate) {
        const auto late_births = counts.births - births_before_late_window;
        const auto outcome = extinction_tick != 0 ? "extinct" :
                             !multigeneration_birth ? "non_established" :
                             late_births == 0 ? "no_late_births" : "sustained";
        std::cout << "ticks,seed,live,peak_live,births,deaths,late_window_start,late_births,"
                     "extinction_tick,multigeneration_birth,division_attempts,invalid_edits,"
                     "unaffordable_edits,activations,instructions,initial,admitted,rejected,"
                     "dissipated,stored,ledger_balanced,outcome\n";
        std::cout << world.tick() << ',' << config.seed << ',' << world.entities().size() << ','
                  << peak_live << ',' << counts.births << ',' << counts.deaths << ','
                  << late_window_start << ',' << late_births << ',' << extinction_tick << ','
                  << (multigeneration_birth ? "true" : "false") << ',' << counts.attempts << ','
                  << counts.invalid_edits << ',' << counts.unaffordable_edits << ','
                  << counts.activations << ',' << counts.instructions << ',' << ledger.initial << ','
                  << ledger.admitted << ',' << ledger.rejected << ',' << ledger.dissipated << ','
                  << world.stored_energy() << ",true," << outcome << '\n';
        return 0; // Every completed biological outcome is a valid observation.
    }

    std::cout << "fixture,ticks,seed,live,births,deaths,division_attempts,invalid_edits,"
                 "unaffordable_edits,instructions,initial,admitted,rejected,dissipated,stored,"
                 "ledger_balanced,multigeneration_birth,outcome\n";
    std::cout << "replication," << world.tick() << ',' << config.seed << ',' << world.entities().size()
              << ',' << counts.births << ',' << counts.deaths << ',' << counts.attempts << ','
              << counts.invalid_edits << ',' << counts.unaffordable_edits << ',' << counts.instructions
              << ',' << ledger.initial << ',' << ledger.admitted << ',' << ledger.rejected << ','
              << ledger.dissipated << ',' << world.stored_energy() << ",true,"
              << (multigeneration_birth ? "true" : "false") << ',' << (passed ? "pass" : "fail") << '\n';
    return passed ? 0 : 1;
}

} // namespace

int main(int argc, char** argv) {
    if (argc == 2 && std::string_view(argv[1]) == "--help") {
        usage(std::cout);
        return 0;
    }
    try {
        if (argc > 1) {
            if (const auto result = replay_command(argc, argv)) {
                return *result;
            }
        }
        if (argc != 4 || std::string_view(argv[2]) != "--config") {
            usage(std::cerr);
            return 2;
        }
        const std::string_view command(argv[1]);
        if (command != "validate" && command != "fixture" && command != "calibrate") {
            usage(std::cerr);
            return 2;
        }
        const auto config = ebl::read_fixture_config(argv[3]);
        const auto founder = ebl::replication_founder(config.founder_program, config.founder_uptake_request);
        if (founder.size() > config.world.max_genome) {
            throw std::invalid_argument("max_genome is shorter than the replication founder");
        }
        if (command == "validate") {
            std::cout << "Valid fixture configuration\n";
            return 0;
        }
        return run_world(config, founder, command == "calibrate");
    } catch (const std::exception& error) {
        std::cerr << "ebl: " << error.what() << '\n';
        return 2;
    }
}
