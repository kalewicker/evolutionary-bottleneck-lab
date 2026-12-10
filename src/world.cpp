#include "ebl/world.hpp"

#include <algorithm>
#include <numeric>
#include <utility>

namespace ebl {
namespace {

template <typename T>
void shuffle(std::vector<T>& items, Rng& rng) {
    for (auto size = static_cast<std::uint32_t>(items.size()); size > 1; --size) {
        std::swap(items[size - 1], items[rng.bounded(size)]);
    }
}

std::uint32_t immediate(Instr instruction) {
    return 256U * instruction.b + instruction.c;
}

std::uint32_t branch_target(std::uint32_t pc, std::uint32_t length, Instr instruction) {
    auto offset = static_cast<std::int32_t>(immediate(instruction));
    if (offset >= 32768) {
        offset -= 65536;
    }
    const auto size = static_cast<std::int32_t>(length);
    const auto target = (static_cast<std::int32_t>(pc) + offset) % size;
    return static_cast<std::uint32_t>((target + size) % size);
}

std::uint32_t division_cost(std::size_t length) {
    return 8U + static_cast<std::uint32_t>((length + 3) / 4);
}

bool roll(Rng& rng, std::uint32_t ppm) {
    return ppm > 0 && rng.bounded(1'000'000) < ppm;
}

struct FoodOffer {
    std::uint32_t direct, raw;
};

using FoodTransition = std::array<FoodOffer, 2>;

constexpr std::array food_transitions{
    FoodTransition{FoodOffer{12, 4}, FoodOffer{8, 8}},  // mixed
    FoodTransition{FoodOffer{14, 0}, FoodOffer{12, 0}}, // yield_sham
    FoodTransition{FoodOffer{12, 4}, FoodOffer{5, 11}}, // mixed_5_11
    FoodTransition{FoodOffer{14, 0}, FoodOffer{11, 0}}, // yield_sham_5_11
    FoodTransition{FoodOffer{12, 0}, FoodOffer{5, 0}},  // direct_match_5_11
};
static_assert(food_transitions.size() == static_cast<std::size_t>(FoodSchedule::direct_match_5_11));

} // namespace

Instr random_instruction(Rng& rng, bool processing) {
    const auto selected = rng.bounded(processing ? 22U : 21U);
    const auto op = selected == 21 ? Op::process : static_cast<Op>(selected);
    const auto operand = [&] { return static_cast<std::uint8_t>(rng.bounded(256)); };
    return {op, operand(), operand(), operand()};
}

World::World(WorldConfig config, std::uint64_t seed, const Genome& founder)
    : World(config, seed, std::span<const Genome>(&founder, 1)) {}

World::World(WorldConfig config, std::uint64_t seed, std::span<const Genome> founders)
    : World(config, Rng::derived(seed, Stream::scheduler), Rng::derived(seed, Stream::mutation)) {
    if (founders.size() != 1 && founders.size() != config.founders) {
        throw std::invalid_argument("provide one genome or one genome per founder");
    }
    for (const auto& genome : founders) {
        if (genome.size() < 4 || genome.size() > config.max_genome) {
            throw std::invalid_argument("founder genome outside configured length bounds");
        }
    }
    auto rng = Rng::derived(seed, Stream::initialization);
    cells_.resize(config.width * config.height);
    std::vector<std::uint32_t> positions(cells_.size());
    std::iota(positions.begin(), positions.end(), 0U);
    shuffle(positions, rng);
    for (std::uint32_t i = 0; i < config.founders; ++i) {
        add_organism(positions[i], config.founder_energy, 0, next_id_, founders[founders.size() == 1 ? 0 : i], 0);
    }
    ledger_.initial = static_cast<std::uint64_t>(config.founder_energy) * config.founders;
}

World::World(WorldConfig config, Rng scheduler, Rng mutation)
    : config_(config), scheduler_(scheduler), mutation_(mutation) {
    validate(config);
}

EntityId World::add_organism(std::uint32_t cell, std::uint32_t energy, EntityId parent,
                             EntityId founder, Genome genome, std::uint64_t born_at) {
    if (next_id_ == std::numeric_limits<EntityId>::max()) {
        throw std::overflow_error("entity ID counter exhausted");
    }
    Organism child;
    child.parent = parent;
    child.founder = founder;
    child.born_at = born_at;
    child.cell = cell;
    child.energy = energy;
    child.memory.resize(16);
    child.genome = std::move(genome);
    const auto id = next_id_;
    entities_.emplace(id, std::move(child));
    cells_[cell].occupant = id;
    ++next_id_;
    return id;
}

std::uint32_t World::neighbor(std::uint32_t cell, std::uint32_t direction) const {
    auto x = cell % config_.width;
    auto y = cell / config_.width;
    switch (direction % 4U) {
        case 0: y = (y + config_.height - 1) % config_.height; break;
        case 1: x = (x + 1) % config_.width; break;
        case 2: y = (y + 1) % config_.height; break;
        case 3: x = (x + config_.width - 1) % config_.width; break;
    }
    return y * config_.width + x;
}

bool World::pay(Organism& organism, std::uint32_t cost) {
    if (organism.energy < cost) {
        return false;
    }
    checked_add(ledger_.dissipated, cost);
    organism.energy -= cost;
    return true;
}

void World::die(EntityId id, std::vector<LifecycleEvent>* events, bool lifespan_expired) {
    const auto& organism = entities_.at(id);
    if (events) {
        events->push_back({EventKind::death, id, organism.parent, organism.founder,
                           organism.cell, {}, lifespan_expired});
    }
    checked_add(ledger_.dissipated, organism.energy);
    cells_[organism.cell].occupant = 0;
    entities_.erase(id);
    checked_add(counters_.deaths, 1);
}

std::uint32_t World::renew(std::uint32_t& stock, std::uint32_t offered) {
    const auto admitted = std::min(offered, config_.resource_cap - stock);
    checked_add(ledger_.admitted, admitted);
    checked_add(ledger_.rejected, offered - admitted);
    stock += admitted;
    return admitted;
}

bool World::process(Cell& cell, std::uint8_t recipe, std::uint32_t requested, FeedingEvent* observation) {
    if (!config_.processing_enabled || (recipe != 1 && recipe != 2)) {
        return false;
    }
    const bool first = recipe == 1;
    auto& input = first ? cell.r1 : cell.r2;
    auto& output = first ? cell.r2 : cell.food;
    auto& counter = first ? processing_.stage_one_batches : processing_.stage_two_batches;
    const auto consumed = first ? 4U : 3U;
    const auto produced = consumed - 1;
    const auto batch_request = std::min(requested, 16U);
    const auto room = config_.resource_cap - output;
    const auto batches = std::min({batch_request, input / consumed, room / produced});
    if (observation) {
        observation->action = first ? FeedingAction::process_r1 : FeedingAction::process_r2;
        observation->requested = batch_request;
        observation->input_stock = input;
        observation->output_room = room;
        observation->amount = batches;
    }
    checked_add(counter, batches);
    checked_add(ledger_.dissipated, batches);
    input -= batches * consumed;
    output += batches * produced;
    return batches > 0;
}

void World::assign_food_schedule(FoodSchedule schedule) {
    const auto index = static_cast<std::size_t>(schedule);
    if (!config_.processing_enabled || config_.influx != 16 || config_.influx_r1 != 0 ||
        food_schedule_ != FoodSchedule::fixed || index == 0 || index > food_transitions.size()) {
        throw std::invalid_argument("food transition requires a fixed direct offer of 16 R0 and processing enabled");
    }
    food_schedule_ = schedule;
    food_transition_tick_ = tick_;
}

void World::step(std::vector<LifecycleEvent>* events, std::vector<FeedingEvent>* feeding) {
    if (tick_ == std::numeric_limits<std::uint64_t>::max()) {
        throw std::overflow_error("tick counter exhausted");
    }
    auto offered_r0 = config_.influx;
    auto offered_r1 = config_.influx_r1;
    if (food_schedule_ != FoodSchedule::fixed) {
        const auto index = static_cast<std::size_t>(food_schedule_) - 1;
        const auto phase = tick_ - food_transition_tick_ < food_transition_window ? 0U : 1U;
        const auto offer = food_transitions[index][phase];
        offered_r0 = offer.direct;
        offered_r1 = offer.raw;
    }
    for (std::uint32_t i = 0; i < cells_.size(); ++i) {
        auto& cell = cells_[i];
        if (i % config_.width % config_.source_stride == 0 &&
            i / config_.width % config_.source_stride == 0) {
            const auto added = renew(cell.food, offered_r0);
            if (config_.processing_enabled) {
                const auto raw = renew(cell.r1, offered_r1);
                checked_add(processing_.admitted_r0, added);
                checked_add(processing_.rejected_r0, offered_r0 - added);
                checked_add(processing_.admitted_r1, raw);
                checked_add(processing_.rejected_r1, offered_r1 - raw);
            }
        }
        if (cell.signal > 0) {
            --cell.signal;
        }
    }

    std::vector<EntityId> active;
    active.reserve(entities_.size());
    for (auto position = entities_.begin(); position != entities_.end();) {
        const auto& [id, organism] = *position++;
        if (config_.lifespan_ticks != 0 && tick_ - organism.born_at >= config_.lifespan_ticks) {
            die(id, events, true);
        } else {
            active.push_back(id);
        }
    }
    shuffle(active, scheduler_);
    for (const auto id : active) {
        auto& organism = entities_.at(id);
        checked_add(counters_.activations, 1);
        const auto stride = config_.genome_maintenance_stride;
        const auto maintenance = stride == 0 ? 0U :
                                 (static_cast<std::uint32_t>(organism.genome.size()) + stride - 1) / stride;
        if (!pay(organism, 1 + maintenance)) {
            die(id, events);
            continue;
        }
        for (std::uint32_t i = 0; i < config_.quantum; ++i) {
            if (!pay(organism, 1)) {
                die(id, events);
                break;
            }
            checked_add(counters_.instructions, 1);
            execute(id, organism, events, feeding);
        }
    }
    ++tick_;
}

void World::assign_insertion_policy(InsertionPolicy policy) {
    if (insertion_policy_ != InsertionPolicy::ordinary ||
        (policy != InsertionPolicy::random_block && policy != InsertionPolicy::duplication)) {
        throw std::invalid_argument("insertion treatment must be assigned once to an ordinary world");
    }
    insertion_policy_ = policy;
}

MutationResult mutate_offspring(Genome& genome, const WorldConfig& config, InsertionPolicy policy, Rng& rng) {
    MutationResult result;
    auto& block = result.block;
    for (auto& instruction : genome) {
        if (roll(rng, config.point_ppm)) {
            ++result.attempts;
            instruction = random_instruction(rng, config.processing_enabled != 0);
        }
    }
    if (roll(rng, config.insert_ppm)) {
        ++result.attempts;
        const auto before = static_cast<std::uint32_t>(genome.size());
        if (policy == InsertionPolicy::ordinary) {
            const auto pos = rng.bounded(before + 1);
            genome.insert(genome.begin() + pos, random_instruction(rng, config.processing_enabled != 0));
        } else {
            const auto length = 2 + rng.bounded(std::min(8U, before) - 1);
            const auto gap = rng.bounded(before + 1);
            const auto source = rng.bounded(before - length + 1);
            // Both treatments consume the same main-stream draws for a matched attempt.
            Rng words(rng.next(), 1);
            Genome payload;
            if (policy == InsertionPolicy::duplication) {
                payload.assign(genome.begin() + source, genome.begin() + source + length);
            } else {
                for (std::uint32_t i = 0; i < length; ++i) {
                    payload.push_back(random_instruction(words, config.processing_enabled != 0));
                }
            }
            genome.insert(genome.begin() + gap, payload.begin(), payload.end());
            block = BlockInsertion{before, length, gap, source, length};
        }
    }
    if (roll(rng, config.delete_ppm)) {
        ++result.attempts;
        const auto pos = rng.bounded(static_cast<std::uint32_t>(genome.size()));
        if (block && pos >= block->gap && pos - block->gap < block->length) {
            --block->retained;
        }
        genome.erase(genome.begin() + pos);
    }
    return result;
}

bool World::divide(EntityId id, Organism& parent, std::vector<LifecycleEvent>* events) {
    checked_add(counters_.attempts, 1);
    if (parent.offspring.size() < 4 || parent.energy < config_.child_energy ||
        parent.energy - config_.child_energy < division_cost(parent.offspring.size())) {
        return false;
    }

    auto target = parent.cell;
    for (std::uint32_t i = 0; i < 4; ++i) {
        const auto cell = neighbor(parent.cell, parent.facing + i);
        if (cells_[cell].occupant == 0) {
            target = cell;
            break;
        }
    }
    if (target == parent.cell) {
        return false;
    }

    auto genome = parent.offspring;
    const auto block = mutate_offspring(genome, config_, insertion_policy_, mutation_).block;
    const auto record = [&](DivisionOutcome outcome, std::uint32_t paid) {
        if (block && events) {
            events->push_back({EventKind::block_insertion, 0, id, parent.founder, target,
                               InsertionEvent{*block, static_cast<std::uint32_t>(genome.size()),
                                              paid, insertion_policy_, outcome}});
        }
    };
    if (genome.size() < 4 || genome.size() > config_.max_genome) {
        checked_add(counters_.invalid_edits, 1);
        record(DivisionOutcome::invalid_length, 0);
        return false;
    }
    const auto cost = division_cost(genome.size());
    if (parent.energy - config_.child_energy < cost) {
        checked_add(counters_.unaffordable_edits, 1);
        record(DivisionOutcome::unaffordable, 0);
        return false;
    }

    record(DivisionOutcome::born, cost);
    const auto child = add_organism(target, config_.child_energy, id, parent.founder,
                                    std::move(genome), tick_ + 1);
    pay(parent, cost);
    parent.energy -= config_.child_energy;
    parent.offspring.clear();
    checked_add(counters_.births, 1);
    if (events) {
        events->push_back({EventKind::birth, child, id, parent.founder, target});
    }
    return true;
}

void World::execute(EntityId id, Organism& organism, std::vector<LifecycleEvent>* events,
                    std::vector<FeedingEvent>* feeding) {
    const auto pc = organism.pc;
    const auto instruction = organism.genome[pc];
    const auto length = static_cast<std::uint32_t>(organism.genome.size());
    organism.pc = (pc + 1) % length;
    auto& registers = organism.registers;
    auto& output = registers[instruction.a % 8U];
    const auto a = output;
    const auto b = registers[instruction.b % 8U];
    const auto c = registers[instruction.c % 8U];
    const auto status = [&](bool success) { registers[7] = success ? 1U : 0U; };
    auto& cell = cells_[organism.cell];

    switch (instruction.op) {
        case Op::nop: break;
        case Op::li: output = immediate(instruction); break;
        case Op::mov: output = b; break;
        case Op::add: output = b + c; break;
        case Op::sub: output = b - c; break;
        case Op::nand: output = ~(b & c); break;
        case Op::cmp: output = b == c ? 1U : 0U; break;
        case Op::jnz:
            if (a == 0) {
                break;
            }
            [[fallthrough]];
        case Op::jmp: organism.pc = branch_target(pc, length, instruction); break;
        case Op::call: {
            const bool available = organism.stack.size() < 16;
            if (available) {
                organism.stack.push_back(organism.pc);
                organism.pc = branch_target(pc, length, instruction);
            }
            status(available);
            break;
        }
        case Op::ret: {
            const bool available = !organism.stack.empty();
            if (available) {
                organism.pc = organism.stack.back();
                organism.stack.pop_back();
            }
            status(available);
            break;
        }
        case Op::read: {
            const bool valid = b < organism.memory.size();
            output = valid ? organism.memory[b] : 0U;
            status(valid);
            break;
        }
        case Op::write: {
            const bool valid = a < organism.memory.size();
            if (valid) {
                organism.memory[a] = b;
            }
            status(valid);
            break;
        }
        case Op::alloc: {
            const bool valid = a <= config_.max_memory_words - organism.memory.size() && pay(organism, a);
            if (valid) {
                organism.memory.resize(organism.memory.size() + a);
            }
            status(valid);
            break;
        }
        case Op::sense: {
            const auto location = instruction.b == 0 ? organism.cell :
                                  neighbor(organism.cell, static_cast<std::uint32_t>(instruction.b) - 1);
            const auto& observed = cells_[location];
            bool valid = instruction.b <= 4;
            if (valid) {
                switch (instruction.c) {
                    case 0: output = observed.food; break;
                    case 1: output = observed.occupant != 0 ? 1U : 0U; break;
                    case 2: output = observed.signal; break;
                    case 3: output = organism.energy; valid = instruction.b == 0; break;
                    case 4: output = length; valid = instruction.b == 0; break;
                    case 5: output = observed.r1; valid = config_.processing_enabled != 0; break;
                    case 6: output = observed.r2; valid = config_.processing_enabled != 0; break;
                    default: valid = false; break;
                }
            }
            if (!valid) {
                output = 0;
            }
            status(valid);
            break;
        }
        case Op::turn: organism.facing = a % 4U; status(true); break;
        case Op::move: {
            const auto destination = neighbor(organism.cell, organism.facing);
            const bool moved = cells_[destination].occupant == 0 && pay(organism, 2);
            if (moved) {
                cell.occupant = 0;
                organism.cell = destination;
                cells_[destination].occupant = id;
            }
            status(moved);
            break;
        }
        case Op::absorb: {
            const auto requested = std::min(a, config_.uptake_cap);
            const auto room = config_.energy_cap - organism.energy;
            const auto amount = std::min({requested, cell.food, room});
            const bool absorbed = b == 0 && amount > 0;
            if (feeding && config_.processing_enabled && b == 0) {
                feeding->push_back({id, organism.founder, FeedingAction::absorb, requested, cell.food, room, amount});
            }
            if (absorbed) {
                if (config_.processing_enabled) {
                    checked_add(processing_.absorbed_r0, amount);
                }
                cell.food -= amount;
                organism.energy += amount;
            }
            status(absorbed);
            break;
        }
        case Op::emit: {
            const bool emitted = b == 0 && a > 0 && a <= config_.resource_cap - cell.signal &&
                                 pay(organism, a);
            if (emitted) {
                cell.signal += a;
            }
            status(emitted);
            break;
        }
        case Op::copy: {
            const bool copied = a < length && organism.offspring.size() < config_.max_genome &&
                                pay(organism, 1);
            if (copied) {
                organism.offspring.push_back(organism.genome[a]);
            }
            status(copied);
            break;
        }
        case Op::divide: status(divide(id, organism, events)); break;
        case Op::process: {
            FeedingEvent observation{id, organism.founder, FeedingAction::process_r1, 0, 0, 0, 0};
            status(process(cell, instruction.c, a, feeding ? &observation : nullptr));
            if (feeding && config_.processing_enabled && (instruction.c == 1 || instruction.c == 2)) {
                feeding->push_back(observation);
            }
            break;
        }
        case Op::build:
        case Op::transfer: status(false); break;
        default: break; // Undefined opcode is NOP.
    }
}

std::uint64_t World::stored_energy() const {
    std::uint64_t total{};
    for (const auto& cell : cells_) {
        checked_add(total, cell.food);
        if (config_.processing_enabled) {
            checked_add(total, cell.r1);
            checked_add(total, cell.r2);
        }
    }
    for (const auto& [id, organism] : entities_) {
        checked_add(total, organism.energy);
    }
    return total;
}

bool World::balanced() const {
    auto supplied = ledger_.initial;
    checked_add(supplied, ledger_.admitted);
    auto accounted = stored_energy();
    checked_add(accounted, ledger_.dissipated);
    return supplied == accounted && (!config_.processing_enabled || processing_balanced());
}

bool World::processing_balanced() const {
    const auto& p = processing_;
    if (p.admitted_r0 > ledger_.admitted || ledger_.admitted - p.admitted_r0 != p.admitted_r1 ||
        p.rejected_r0 > ledger_.rejected || ledger_.rejected - p.rejected_r0 != p.rejected_r1 ||
        p.stage_two_batches > p.stage_one_batches) {
        return false;
    }
    std::uint64_t stored_r0 = 0, stored_r1 = 0, stored_r2 = 0;
    for (const auto& cell : cells_) {
        stored_r0 += cell.food;
        stored_r1 += cell.r1;
        stored_r2 += cell.r2;
    }
    if (stored_r1 > p.admitted_r1) {
        return false;
    }
    const auto converted_r1 = p.admitted_r1 - stored_r1;
    if (converted_r1 % 4 != 0 || converted_r1 / 4 != p.stage_one_batches ||
        stored_r2 != 3 * (p.stage_one_batches - p.stage_two_batches)) {
        return false;
    }
    const auto r0_supply = p.admitted_r0 + 2 * p.stage_two_batches;
    return stored_r0 <= r0_supply && r0_supply - stored_r0 == p.absorbed_r0;
}

} // namespace ebl
