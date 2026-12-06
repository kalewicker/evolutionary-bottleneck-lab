#include "ebl/accessibility.hpp"
#include "ebl/world.hpp"

#include <array>
#include <iostream>
#include <limits>
#include <stdexcept>

namespace {

void require(bool condition, const char* message) {
    if (!condition) {
        throw std::runtime_error(message);
    }
}

void rng_contract() {
    ebl::Rng rng(42, 54);
    constexpr std::array expected{0xa15c02b7U, 0x7b47f409U, 0xba1d3330U,
                                  0x83d2f293U, 0xbfa4784bU, 0xcbed606eU};
    for (const auto value : expected) {
        require(rng.next() == value, "PCG32 golden sequence changed");
    }
    auto scheduler = ebl::Rng::derived(42, ebl::Stream::scheduler);
    auto mutation = ebl::Rng::derived(42, ebl::Stream::mutation);
    require(scheduler.next() != mutation.next(), "domain derivation fixture collided");

    auto count = std::numeric_limits<std::uint64_t>::max();
    try {
        ebl::checked_add(count, 1);
        throw std::logic_error("unchecked counter overflow");
    } catch (const std::overflow_error&) {
        require(count == std::numeric_limits<std::uint64_t>::max(), "overflow changed counter");
    }
}

void division_contract() {
    using ebl::Op;
    const ebl::Genome program{{Op::copy}, {Op::copy}, {Op::copy}, {Op::copy},
                              {Op::divide}, {Op::li, 1, 0, 32}, {Op::absorb, 1}, {Op::divide}};
    ebl::WorldConfig c;
    c.width = c.height = 4;
    c.founders = 1;
    c.energy_cap = c.founder_energy = 21;
    c.child_energy = 2;
    c.quantum = 5;
    c.influx = 16;
    ebl::World control(c, 29, program);
    control.step();
    const auto& newborn = control.entities().at(2);
    require(control.counters().births == 1 && control.entities().size() == 2,
            "unedited child was affordable");
    require(newborn.parent == 1 && newborn.born_at == 1 && newborn.energy == 2 && newborn.pc == 0,
            "newborn activated too early or got incorrect initial state");
    require(newborn.genome == ebl::Genome(4, {Op::copy}), "birth did not use offspring buffer");
    require(control.entities().at(1).offspring.empty(), "successful birth left a full buffer");
    require(control.balanced(), "successful division went out of balance");

    c.insert_ppm = 1'000'000;
    ebl::World insertion(c, 29, program);
    auto expected_rng = ebl::Rng::derived(29, ebl::Stream::mutation);
    expected_rng.bounded(1'000'000);
    expected_rng.bounded(5);
    expected_rng.bounded(21);
    for (int i = 0; i < 3; ++i) {
        expected_rng.bounded(256);
    }
    insertion.step();
    const auto& parent = insertion.entities().at(1);
    require(insertion.entities().size() == 1 && insertion.counters().births == 0 &&
            insertion.counters().unaffordable_edits == 1, "long edit did not reject division");
    require(parent.energy == 11 && parent.offspring == ebl::Genome(4, {Op::copy}) &&
            parent.registers[7] == 0, "unaffordable edit changed parent state");
    require(insertion.mutation_state() == expected_rng.state(), "rejected birth consumed wrong draws");
    require(insertion.balanced(), "rejected division went out of balance");
    insertion.step();
    require(insertion.counters().births == 1 && insertion.entities().at(2).genome.size() == 5,
            "rejected birth used an ID or could not retry with the preserved buffer");
    require(insertion.balanced(), "retried division went out of balance");

    c.insert_ppm = 0;
    c.delete_ppm = 1'000'000;
    ebl::World deletion(c, 29, program);
    deletion.step();
    require(deletion.counters().invalid_edits == 1 && deletion.counters().births == 0 &&
            deletion.entities().at(1).offspring.size() == 4 && deletion.balanced(),
            "below-minimum-length offspring was repaired or committed");
}

void control_flow_contract() {
    using ebl::Op;
    const ebl::Genome program{{Op::call, 0, 0, 3}, {Op::jmp, 0, 255, 254},
                             {Op::nop}, {Op::ret}};
    ebl::WorldConfig c;
    c.founders = 1;
    c.quantum = 1;
    ebl::World world(c, 0, program);
    world.step();
    require(world.entities().at(1).pc == 3 && world.entities().at(1).stack == std::vector{1U},
            "CALL did not push the next PC");
    world.step();
    require(world.entities().at(1).pc == 1 && world.entities().at(1).stack.empty(),
            "RET did not restore the next PC");
    world.step();
    require(world.entities().at(1).pc == 3, "negative relative jump did not wrap");
    world.step();
    require(world.entities().at(1).pc == 0 && world.entities().at(1).registers[7] == 0,
            "empty RET failed to advance and report failure");
}

void matched_insertions_contract() {
    using ebl::DivisionOutcome;
    using ebl::InsertionPolicy;
    using ebl::Op;
    ebl::Genome program;
    for (std::uint8_t index = 0; index < 8; ++index) {
        program.push_back({Op::li, 0, 0, index});
        program.push_back({Op::copy});
    }
    program.push_back({Op::divide});
    const ebl::Genome buffer(program.begin(), program.begin() + 8);
    ebl::WorldConfig config;
    config.width = config.height = 4;
    config.founders = 1;
    config.founder_energy = 60;
    config.child_energy = 2;
    config.quantum = 17;
    config.insert_ppm = 1'000'000;
    bool differing_payloads = false;
    std::array<bool, 9> observed_lengths{};
    for (std::uint64_t seed = 0; seed < 64; ++seed) {
        ebl::World ancestor(config, seed, program);
        const auto pinned = ancestor.checkpoint();
        auto sham = ebl::World::restore(pinned);
        auto duplication = ebl::World::restore(pinned);
        sham.assign_insertion_policy(InsertionPolicy::random_block);
        duplication.assign_insertion_policy(InsertionPolicy::duplication);
        std::vector<ebl::LifecycleEvent> left, right;
        sham.step(&left);
        duplication.step(&right);
        require(left.size() == 2 && right.size() == 2 && left[0].insertion && right[0].insertion &&
                left[1].kind == ebl::EventKind::birth && right[1].kind == ebl::EventKind::birth,
                "matched fixture did not emit an insertion and birth in both arms");
        const auto& control = *left[0].insertion;
        const auto& copied = *right[0].insertion;
        const auto block = copied.block;
        require(block.before == 8 && block.length >= 2 && block.length <= 8 &&
                block.gap <= 8 && block.source + block.length <= 8 &&
                block.length == control.block.length && block.gap == control.block.gap &&
                block.source == control.block.source && control.paid == copied.paid &&
                sham.mutation_state() == duplication.mutation_state(),
                "matched arms differed in edit opportunity or energy cost");
        observed_lengths[block.length] = true;
        auto expected = buffer;
        expected.insert(expected.begin() + block.gap, buffer.begin() + block.source,
                        buffer.begin() + block.source + block.length);
        const auto& sham_genome = sham.entities().at(2).genome;
        auto sham_backbone = sham_genome;
        sham_backbone.erase(sham_backbone.begin() + block.gap,
                            sham_backbone.begin() + block.gap + block.length);
        require(duplication.entities().at(2).genome == expected && sham_backbone == buffer,
                "insertion changed instructions outside its payload or copied the wrong block");
        differing_payloads |= sham_genome != expected;
        require(sham.balanced() && duplication.balanced() && ancestor.checkpoint() == pinned &&
                ebl::World::restore(duplication.checkpoint()).insertion_policy() == InsertionPolicy::duplication,
                "accounting, ancestral state or checkpoint treatment changed");

        ancestor.step();
        require(ancestor.entities().at(2).genome.size() == 9, "ordinary insertion changed length");
    }
    require(differing_payloads, "sham payloads never differed from duplicated blocks");
    for (std::size_t length = 2; length <= 8; ++length) {
        require(observed_lengths[length], "fixture failed to exercise one block length");
    }

    config.founder_energy = 38; // Exactly enough for the unedited length eight.
    for (const auto policy : {InsertionPolicy::random_block, InsertionPolicy::duplication}) {
        ebl::World world(config, 1, program);
        world.assign_insertion_policy(policy);
        std::vector<ebl::LifecycleEvent> events;
        world.step(&events);
        require(events.size() == 1 && events[0].insertion &&
                events[0].insertion->outcome == DivisionOutcome::unaffordable &&
                events[0].insertion->paid == 0 && world.entities().at(1).offspring == buffer &&
                world.counters().unaffordable_edits == 1 && world.balanced(),
                "failed insertion changed parent buffer or charged a birth");
    }

    const auto replicator = ebl::replication_founder();
    config.max_genome = static_cast<std::uint32_t>(replicator.size());
    config.founder_energy = 128;
    config.quantum = 4;
    for (const auto policy : {InsertionPolicy::random_block, InsertionPolicy::duplication}) {
        ebl::World capped(config, 1, replicator);
        capped.assign_insertion_policy(policy);
        std::vector<ebl::LifecycleEvent> events;
        for (int i = 0; i < 64 && events.empty(); ++i) {
            capped.step(&events);
        }
        require(events.size() == 1 && events[0].insertion &&
                events[0].insertion->outcome == DivisionOutcome::invalid_length &&
                events[0].insertion->paid == 0 &&
                capped.entities().at(1).offspring == replicator &&
                capped.counters().births == 0 && capped.counters().invalid_edits == 1 && capped.balanced(),
                "treated insertion bypassed the genome cap");
    }
}

void check_invariants(const ebl::World& world, const ebl::WorldConfig& c) {
    require(world.balanced(), "exact energy accounting failed");
    std::size_t occupied = 0;
    for (std::size_t i = 0; i < world.cells().size(); ++i) {
        const auto& cell = world.cells()[i];
        require(cell.food <= c.resource_cap && cell.signal <= c.resource_cap, "cell capacity exceeded");
        if (cell.occupant != 0) {
            require(world.entities().at(cell.occupant).cell == i, "occupancy index disagrees");
            ++occupied;
        }
    }
    require(occupied == world.entities().size(), "entity count disagrees with occupancy");
    for (const auto& [id, organism] : world.entities()) {
        require(id != 0 && world.cells().at(organism.cell).occupant == id, "orphaned entity");
        require(organism.pc < organism.genome.size() && organism.genome.size() >= 4 &&
                organism.genome.size() <= c.max_genome && organism.offspring.size() <= c.max_genome &&
                organism.memory.size() <= c.max_memory_words && organism.stack.size() <= 16 &&
                organism.energy <= c.energy_cap, "invalid VM state");
    }
}

void checkpoint_contract() {
    using ebl::Op;
    const ebl::Genome program{{Op::li, 0, 0, 20}, {Op::alloc, 0}, {Op::write, 1, 0},
                              {Op::call, 0, 0, 3}, {Op::copy, 1}, {Op::nop}, {Op::ret}};
    ebl::WorldConfig c;
    c.founders = 1;
    c.quantum = 1;
    ebl::World initial(c, 75, program);
    for (int tick = 0; tick < 4; ++tick) {
        initial.step();
    }
    const auto& organism = initial.entities().at(1);
    require(organism.memory.size() == 36 && organism.memory[0] == 20 &&
            organism.stack == std::vector{4U}, "checkpoint fixture needs dynamic memory and an active call");
    const auto bytes = initial.checkpoint();
    auto restored = ebl::World::restore(bytes);
    require(restored.checkpoint() == bytes, "checkpoint round trip changed bytes");
    for (int tick = 0; tick < 3; ++tick) {
        initial.step();
        restored.step();
        require(restored.checkpoint() == initial.checkpoint(), "live VM state diverged after restore");
    }
    require(restored.entities().at(1).offspring.size() == 1, "fixture failed to execute COPY after return");
    require(ebl::World::restore(restored.checkpoint()).entities() == restored.entities(),
            "checkpoint lost a partial offspring buffer");
}

void replication_contract() {
    ebl::WorldConfig c;
    c.width = c.height = 16;
    c.point_ppm = 5'000;
    c.insert_ppm = c.delete_ppm = 50'000;
    const auto founder = ebl::replication_founder();
    ebl::World first(c, 42, founder);
    ebl::World second(c, 42, founder);
    bool mutation_observed = false;
    for (int i = 0; i < 512; ++i) {
        first.step();
        second.step();
        check_invariants(first, c);
        require(first.cells() == second.cells() && first.entities() == second.entities() &&
                first.counters() == second.counters() && first.ledger() == second.ledger() &&
                first.mutation_state() == second.mutation_state(), "same seed diverged");
        for (const auto& [id, organism] : first.entities()) {
            mutation_observed |= organism.parent != 0 && organism.genome != founder;
        }
    }
    require(first.counters().births > 0 && !first.entities().empty() && mutation_observed,
            "mutation-enabled development fixture did not reproduce with variation");
}

void off_source_newborn_contract() {
    ebl::WorldConfig c;
    c.width = c.height = 8;
    c.founders = 1;
    c.source_stride = 2;
    const auto program = ebl::replication_founder(ebl::FounderProgram::foraging);
    ebl::World world(c, 42, program);
    const auto is_source = [&](std::uint32_t cell) {
        return cell % c.width % c.source_stride == 0 && cell / c.width % c.source_stride == 0;
    };
    bool newborn_found_food = false;
    bool newborn_reproduced = false;
    for (int tick = 0; tick < 512; ++tick) {
        world.step();
        check_invariants(world, c);
        const auto child = world.entities().find(2);
        if (child != world.entities().end()) {
            const auto& newborn = child->second;
            if (newborn.born_at == world.tick()) {
                require(newborn.parent == 1 && !is_source(newborn.cell) && newborn.genome == program,
                        "fixture did not produce an unmutated off-source newborn");
            }
            if (!newborn_found_food) {
                require(newborn.offspring.empty(), "newborn copied before seeking food");
                newborn_found_food = is_source(newborn.cell) && world.cells()[newborn.cell].food > 0;
            }
        }
        for (const auto& [id, organism] : world.entities()) {
            if (organism.parent == 2) {
                require(organism.genome == program, "mutation-off grandchild changed code");
                newborn_reproduced = true;
            }
        }
        if (newborn_reproduced) {
            break;
        }
    }
    require(newborn_found_food && newborn_reproduced, "off-source newborn failed to forage and divide");
}

void feeding_trace_contract() {
    ebl::WorldConfig config;
    config.width = config.height = 4;
    config.founders = config.processing_enabled = 1;
    config.influx = 5;
    config.influx_r1 = 11;
    const ebl::Genome program{{ebl::Op::li, 0, 0, 32}, {ebl::Op::process, 0, 0, 1},
                              {ebl::Op::process, 0, 0, 2}, {ebl::Op::absorb, 0, 1, 0}};
    ebl::World traced(config, 1, program), plain(config, 1, program);
    std::vector<ebl::FeedingEvent> observations;
    traced.step(nullptr, &observations);
    plain.step();
    require(traced.checkpoint() == plain.checkpoint(), "feeding trace changed the checkpoint");
    require(observations.size() == 3, "feeding trace omitted an action");
    const auto& first = observations[0];
    const auto& second = observations[1];
    const auto& uptake = observations[2];
    require(first.action == ebl::FeedingAction::process_r1 && first.entity == 1 && first.founder == 1 &&
            first.requested == 16 && first.input_stock == 11 && first.output_room == 256 && first.amount == 2,
            "R1 conversion trace did not record pre-action stocks and realized batches");
    require(second.action == ebl::FeedingAction::process_r2 && second.requested == 16 &&
            second.input_stock == 6 && second.output_room == 251 && second.amount == 2,
            "R2 conversion trace did not record pre-action stocks and realized batches");
    require(uptake.action == ebl::FeedingAction::absorb && uptake.requested == 32 && uptake.input_stock == 9 &&
            uptake.output_room == config.energy_cap - config.founder_energy + 5 && uptake.amount == 9,
            "uptake trace did not record pre-action stocks and realized amount");
}

void arbitrary_genome_contract() {
    ebl::WorldConfig c;
    c.width = c.height = 4;
    c.founders = 1;
    ebl::Rng rng(1, 1);
    for (std::uint64_t seed = 0; seed < 1'000; ++seed) {
        ebl::Genome genome(4 + rng.bounded(32));
        for (auto& instruction : genome) {
            instruction = {
                static_cast<ebl::Op>(rng.bounded(32)), static_cast<std::uint8_t>(rng.bounded(256)),
                static_cast<std::uint8_t>(rng.bounded(256)), static_cast<std::uint8_t>(rng.bounded(256)),
            };
        }
        ebl::World world(c, seed, genome);
        for (int tick = 0; tick < 64; ++tick) {
            const auto before = world.counters().instructions;
            world.step();
            require(world.counters().instructions - before <= c.width * c.height * c.quantum,
                    "instruction quantum exceeded");
            check_invariants(world, c);
        }
    }
}

void challenge_bounds_contract() {
    for (const auto length : {4U, 1024U}) {
        const ebl::Genome genome(length, {ebl::Op::nop});
        auto rng = ebl::Rng::derived(23, ebl::Stream::probe_edits);
        const auto report = ebl::b01::sample_edits(genome, 2, rng);
        require(report.edits.size() == 6, "structural bounds removed scheduled attempts");
        for (const auto& edit : report.edits) {
            const bool invalid = (length == 4 && edit.kind == ebl::b01::EditKind::deletion) ||
                                 (length == 1024 && edit.kind == ebl::b01::EditKind::insertion);
            require(edit.site.has_value() == !invalid && edit.phenotype.has_value() == !invalid,
                    "structural bounds did not match the sampled outcome");
        }
    }
}

} // namespace

int main() {
    try {
        rng_contract();
        division_contract();
        matched_insertions_contract();
        control_flow_contract();
        checkpoint_contract();
        replication_contract();
        feeding_trace_contract();
        off_source_newborn_contract();
        challenge_bounds_contract();
        arbitrary_genome_contract();
        std::cout << "World contracts passed\n";
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
