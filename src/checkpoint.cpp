#include "ebl/world.hpp"

#include <algorithm>
#include <array>
#include <stdexcept>
#include <type_traits>

namespace ebl {
namespace {

constexpr std::array<std::uint8_t, 8> magic{'E', 'B', 'L', 'S', 'T', 'A', 'T', 'E'};
constexpr std::uint32_t ordinary_format = 1;
constexpr std::uint32_t treatment_format = 2;
constexpr std::uint32_t processing_format = 3;
constexpr std::uint32_t calibrated_processing_format = 4;
constexpr std::uint32_t lifespan_format = 5;
constexpr std::uint32_t vm_version = 1;

[[noreturn]] void invalid(const char* reason) {
    throw std::invalid_argument(reason);
}

template<class UInt>
void append(std::vector<std::uint8_t>& bytes, UInt value) {
    static_assert(std::is_unsigned_v<UInt>);
    for (std::size_t i = 0; i < sizeof(UInt); ++i) {
        bytes.push_back(static_cast<std::uint8_t>(value >> (8 * i)));
    }
}

class Reader {
public:
    explicit Reader(std::span<const std::uint8_t> bytes) : bytes_(bytes) {}

    template<class UInt>
    UInt read() {
        static_assert(std::is_unsigned_v<UInt>);
        if (bytes_.size() < sizeof(UInt)) {
            invalid("truncated checkpoint");
        }
        std::uint64_t value = 0;
        for (std::size_t i = 0; i < sizeof(UInt); ++i) {
            value |= static_cast<std::uint64_t>(bytes_[i]) << (8 * i);
        }
        bytes_ = bytes_.subspan(sizeof(UInt));
        return static_cast<UInt>(value);
    }

    bool empty() const { return bytes_.empty(); }

private:
    std::span<const std::uint8_t> bytes_;
};

constexpr auto crc_table = [] {
    std::array<std::uint32_t, 256> table{};
    for (std::uint32_t index = 0; index < table.size(); ++index) {
        auto value = index;
        for (int bit = 0; bit < 8; ++bit) {
            value = (value >> 1U) ^ ((0U - (value & 1U)) & 0xedb88320U);
        }
        table[index] = value;
    }
    return table;
}();

std::uint32_t checksum(std::span<const std::uint8_t> bytes) {
    auto crc = 0xffffffffU;
    for (const auto byte : bytes) {
        crc = (crc >> 8U) ^ crc_table[(crc ^ byte) & 0xffU];
    }
    return crc ^ 0xffffffffU;
}

template<class Config, class Visit>
void config_fields(Config& c, Visit visit) {
    visit(c.width, c.height, c.founders, c.quantum, c.max_genome, c.max_memory_words,
          c.founder_energy, c.child_energy, c.energy_cap, c.resource_cap, c.influx,
          c.source_stride, c.uptake_cap, c.point_ppm, c.insert_ppm, c.delete_ppm);
}

template<class LedgerState, class CounterState, class Visit>
void counter_fields(LedgerState& ledger, CounterState& counts, Visit visit) {
    visit(ledger.initial, ledger.admitted, ledger.rejected, ledger.dissipated);
    visit(counts.births, counts.deaths, counts.attempts, counts.activations,
          counts.instructions, counts.invalid_edits, counts.unaffordable_edits);
}

template<class State, class Visit>
void processing_fields(State& p, Visit visit) {
    visit(p.admitted_r0, p.rejected_r0, p.admitted_r1, p.rejected_r1,
          p.stage_one_batches, p.stage_two_batches, p.absorbed_r0);
}

template<class Entity, class Visit>
void organism_fields(Entity& organism, Visit visit) {
    visit(organism.parent, organism.founder, organism.born_at, organism.cell,
          organism.energy, organism.pc, organism.facing);
    for (auto& reg : organism.registers) {
        visit(reg);
    }
}

template<class Vector, class ReadItem>
void read_sequence(Reader& reader, Vector& sequence, std::uint32_t minimum,
                   std::uint32_t maximum, ReadItem read_item) {
    const auto size = reader.read<std::uint32_t>();
    if (size < minimum || size > maximum) {
        invalid("checkpoint sequence length outside VM limits");
    }
    sequence.reserve(size);
    for (std::uint32_t i = 0; i < size; ++i) {
        sequence.push_back(read_item());
    }
}

} // namespace

std::vector<std::uint8_t> World::checkpoint() const {
    std::vector<std::uint8_t> bytes(magic.begin(), magic.end());
    const auto put = [&](auto... values) { (append(bytes, values), ...); };
    const auto sequence = [&](const auto& items, auto put_item) {
        put(static_cast<std::uint32_t>(items.size()));
        for (const auto& item : items) {
            put_item(item);
        }
    };
    const auto instruction = [&](const Instr& instr) {
        put(static_cast<std::uint8_t>(instr.op), instr.a, instr.b, instr.c);
    };
    const bool treated = insertion_policy_ != InsertionPolicy::ordinary;
    const bool processing = config_.processing_enabled != 0;
    const bool lifespan = config_.lifespan_ticks != 0;
    const bool calibrated = config_.genome_maintenance_stride != 0 || food_schedule_ != FoodSchedule::fixed;
    const auto format = lifespan ? lifespan_format : calibrated ? calibrated_processing_format :
                         processing ? processing_format : treated ? treatment_format : ordinary_format;
    put(format, vm_version);
    config_fields(config_, put);
    if (processing) {
        put(config_.influx_r1);
    }
    put(tick_, next_id_);
    for (const auto rng : {scheduler_.snapshot(), mutation_.snapshot()}) {
        put(rng.state, rng.increment);
    }
    counter_fields(ledger_, counters_, put);
    if (processing) {
        processing_fields(processing_, put);
    }
    for (const auto& cell : cells_) {
        put(cell.occupant, cell.food, cell.signal);
        if (processing) {
            put(cell.r1, cell.r2);
        }
    }
    put(static_cast<std::uint32_t>(entities_.size()));
    for (const auto& [id, organism] : entities_) {
        put(id);
        organism_fields(organism, put);
        sequence(organism.memory, put);
        sequence(organism.stack, put);
        sequence(organism.genome, instruction);
        sequence(organism.offspring, instruction);
    }
    if (calibrated || lifespan) {
        put(config_.genome_maintenance_stride, static_cast<std::uint32_t>(food_schedule_),
            food_transition_tick_);
    }
    if (lifespan) {
        put(config_.lifespan_ticks);
    }
    if (treated || processing) {
        put(static_cast<std::uint32_t>(insertion_policy_));
    }
    put(checksum(bytes));
    return bytes;
}

World World::restore(std::span<const std::uint8_t> bytes) {
    constexpr auto footer = sizeof(std::uint32_t);
    if (bytes.size() < magic.size() + 2 * sizeof(std::uint32_t) + footer ||
        !std::equal(magic.begin(), magic.end(), bytes.begin())) {
        invalid("missing checkpoint signature");
    }
    Reader trailer(bytes.last(footer));
    const auto body = bytes.first(bytes.size() - footer);
    if (checksum(body) != trailer.read<std::uint32_t>()) {
        invalid("checkpoint checksum mismatch");
    }

    Reader reader(body.subspan(magic.size()));
    const auto format = reader.read<std::uint32_t>();
    const bool lifespan = format == lifespan_format;
    const bool calibrated = format == calibrated_processing_format || lifespan;
    const bool processing = format == processing_format || calibrated;
    if ((format != ordinary_format && format != treatment_format && !processing) ||
        reader.read<std::uint32_t>() != vm_version) {
        invalid("unsupported checkpoint or VM version");
    }
    const auto get = [&](auto&... values) {
        ((values = reader.read<std::remove_reference_t<decltype(values)>>()), ...);
    };
    WorldConfig config;
    config_fields(config, get);
    if (processing) {
        config.processing_enabled = 1;
        get(config.influx_r1);
    }
    std::uint64_t tick, next_id;
    get(tick, next_id);
    Rng::Snapshot scheduler{}, mutation{};
    get(scheduler.state, scheduler.increment, mutation.state, mutation.increment);
    World world(config, Rng::restore(scheduler), Rng::restore(mutation));
    world.tick_ = tick;
    world.next_id_ = next_id;
    counter_fields(world.ledger_, world.counters_, get);
    if (processing) {
        processing_fields(world.processing_, get);
    }
    if (next_id <= config.founders || world.counters_.births != next_id - config.founders - 1 ||
        world.ledger_.initial != static_cast<std::uint64_t>(config.founders) * config.founder_energy) {
        invalid("checkpoint counters disagree with world configuration");
    }

    world.cells_.resize(config.width * config.height);
    std::uint32_t occupied = 0;
    for (auto& cell : world.cells_) {
        get(cell.occupant, cell.food, cell.signal);
        if (processing) {
            get(cell.r1, cell.r2);
        }
        if (cell.food > config.resource_cap || cell.signal > config.resource_cap ||
            cell.r1 > config.resource_cap || cell.r2 > config.resource_cap) {
            invalid("checkpoint cell exceeds capacity");
        }
        occupied += cell.occupant != 0 ? 1U : 0U;
    }

    const auto entities = reader.read<std::uint32_t>();
    if (entities != occupied || world.counters_.deaths > next_id - 1 ||
        entities != next_id - 1 - world.counters_.deaths) {
        invalid("checkpoint population counters disagree");
    }
    const auto word = [&] { return reader.read<std::uint32_t>(); };
    const auto instruction = [&] {
        return Instr{static_cast<Op>(reader.read<std::uint8_t>()), reader.read<std::uint8_t>(),
                     reader.read<std::uint8_t>(), reader.read<std::uint8_t>()};
    };
    EntityId previous = 0;
    for (std::uint32_t i = 0; i < entities; ++i) {
        const auto id = reader.read<EntityId>();
        Organism organism;
        organism_fields(organism, get);
        if (id <= previous || id >= next_id || organism.cell >= world.cells_.size() ||
            world.cells_[organism.cell].occupant != id || organism.energy > config.energy_cap ||
            organism.facing >= 4 || organism.founder == 0 || organism.founder > config.founders ||
            organism.born_at > tick) {
            invalid("invalid checkpoint organism or occupancy");
        }
        if (id <= config.founders) {
            if (organism.parent != 0 || organism.founder != id || organism.born_at != 0) {
                invalid("invalid checkpoint founder");
            }
        } else if (organism.parent < organism.founder || organism.parent >= id || organism.born_at == 0) {
            invalid("invalid checkpoint ancestry");
        }

        read_sequence(reader, organism.memory, 16, config.max_memory_words, word);
        read_sequence(reader, organism.stack, 0, 16, word);
        read_sequence(reader, organism.genome, 4, config.max_genome, instruction);
        read_sequence(reader, organism.offspring, 0, config.max_genome, instruction);
        if (organism.pc >= organism.genome.size() ||
            std::ranges::any_of(organism.stack, [&](auto pc) { return pc >= organism.genome.size(); })) {
            invalid("invalid checkpoint instruction pointer");
        }
        previous = id;
        world.entities_.emplace_hint(world.entities_.end(), id, std::move(organism));
    }
    if (calibrated) {
        std::uint32_t schedule;
        get(world.config_.genome_maintenance_stride, schedule, world.food_transition_tick_);
        if (lifespan) {
            get(world.config_.lifespan_ticks);
            if (world.config_.lifespan_ticks == 0) {
                invalid("zero lifespan in lifespan checkpoint");
            }
        }
        validate(world.config_);
        if (lifespan && std::ranges::any_of(world.entities_, [&](const auto& entry) {
                return tick - entry.second.born_at > world.config_.lifespan_ticks;
            })) {
            invalid("organism exceeds checkpoint lifespan");
        }
        if (schedule == 0) {
            if (world.food_transition_tick_ != 0 || (!lifespan && world.config_.genome_maintenance_stride == 0)) {
                invalid("noncanonical processing calibration");
            }
        } else {
            if (world.food_transition_tick_ > tick ||
                schedule > static_cast<std::uint32_t>(FoodSchedule::direct_match_5_11)) {
                invalid("invalid food transition in checkpoint");
            }
            const auto start = world.food_transition_tick_;
            world.assign_food_schedule(static_cast<FoodSchedule>(schedule));
            world.food_transition_tick_ = start;
        }
    }
    if (format == treatment_format || processing) {
        const auto policy = reader.read<std::uint32_t>();
        if ((policy == 0 && !processing) ||
            policy > static_cast<std::uint32_t>(InsertionPolicy::duplication)) {
            invalid("invalid insertion policy in treatment checkpoint");
        }
        if (policy != 0) {
            world.assign_insertion_policy(static_cast<InsertionPolicy>(policy));
        }
    }
    if (!reader.empty() || !world.balanced()) {
        invalid("checkpoint has trailing bytes or an invalid energy ledger");
    }
    return world;
}

} // namespace ebl
