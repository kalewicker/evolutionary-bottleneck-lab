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

} // namespace

Instr random_instruction(Rng& rng) {
    const auto op = static_cast<Op>(rng.bounded(21));
    const auto operand = [&] { return static_cast<std::uint8_t>(rng.bounded(256)); };
    return {op, operand(), operand(), operand()};
}

World::World(WorldConfig config, std::uint64_t seed, const Genome& founder)
    : World(config, Rng::derived(seed, Stream::scheduler), Rng::derived(seed, Stream::mutation)) {
    if (founder.size() < 4 || founder.size() > config.max_genome) {
        throw std::invalid_argument("founder genome outside configured length bounds");
    }
    auto rng = Rng::derived(seed, Stream::initialization);
    cells_.resize(config.width * config.height);
    std::vector<std::uint32_t> positions(cells_.size());
    std::iota(positions.begin(), positions.end(), 0U);
    shuffle(positions, rng);
    for (std::uint32_t i = 0; i < config.founders; ++i) {
        add_organism(positions[i], config.founder_energy, 0, next_id_, founder, 0);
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

void World::die(EntityId id, std::vector<LifecycleEvent>* events) {
    const auto& organism = entities_.at(id);
    if (events) {
        events->push_back({EventKind::death, id, organism.parent, organism.founder, organism.cell});
    }
    checked_add(ledger_.dissipated, organism.energy);
    cells_[organism.cell].occupant = 0;
    entities_.erase(id);
    checked_add(counters_.deaths, 1);
}

void World::step(std::vector<LifecycleEvent>* events) {
    if (tick_ == std::numeric_limits<std::uint64_t>::max()) {
        throw std::overflow_error("tick counter exhausted");
    }
    for (std::uint32_t i = 0; i < cells_.size(); ++i) {
        auto& cell = cells_[i];
        if (i % config_.width % config_.source_stride == 0 &&
            i / config_.width % config_.source_stride == 0) {
            const auto added = std::min(config_.influx, config_.resource_cap - cell.food);
            checked_add(ledger_.admitted, added);
            checked_add(ledger_.rejected, config_.influx - added);
            cell.food += added;
        }
        if (cell.signal > 0) {
            --cell.signal;
        }
    }

    std::vector<EntityId> active;
    active.reserve(entities_.size());
    for (const auto& [id, organism] : entities_) {
        active.push_back(id);
    }
    shuffle(active, scheduler_);
    for (const auto id : active) {
        auto& organism = entities_.at(id);
        checked_add(counters_.activations, 1);
        if (!pay(organism, 1)) {
            die(id, events);
            continue;
        }
        for (std::uint32_t i = 0; i < config_.quantum; ++i) {
            if (!pay(organism, 1)) {
                die(id, events);
                break;
            }
            checked_add(counters_.instructions, 1);
            execute(id, organism, events);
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
            instruction = random_instruction(rng);
        }
    }
    if (roll(rng, config.insert_ppm)) {
        ++result.attempts;
        const auto before = static_cast<std::uint32_t>(genome.size());
        if (policy == InsertionPolicy::ordinary) {
            const auto pos = rng.bounded(before + 1);
            genome.insert(genome.begin() + pos, random_instruction(rng));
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
                    payload.push_back(random_instruction(words));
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

void World::execute(EntityId id, Organism& organism, std::vector<LifecycleEvent>* events) {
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
            const auto amount = std::min({a, config_.uptake_cap, cell.food,
                                          config_.energy_cap - organism.energy});
            const bool absorbed = b == 0 && amount > 0;
            if (absorbed) {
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
        case Op::build:
        case Op::transfer:
        case Op::process: status(false); break;
        default: break; // Undefined opcode is NOP.
    }
}

std::uint64_t World::stored_energy() const {
    std::uint64_t total{};
    for (const auto& cell : cells_) {
        checked_add(total, cell.food);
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
    return supplied == accounted;
}

} // namespace ebl
