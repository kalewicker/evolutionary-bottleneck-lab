#pragma once

#include "ebl/config.hpp"
#include "ebl/core.hpp"

#include <array>
#include <cstdint>
#include <map>
#include <optional>
#include <span>
#include <vector>

namespace ebl {

using EntityId = std::uint64_t;

enum class Op : std::uint8_t {
    nop, li, mov, add, sub, nand, cmp, jmp, jnz, call, ret, read, write, alloc,
    sense, turn, move, absorb, emit, copy, divide,
    build, transfer, process,
};

struct Instr {
    Op op{};
    std::uint8_t a{}, b{}, c{};
    bool operator==(const Instr&) const = default;
};

using Genome = std::vector<Instr>;
Genome replication_founder(FounderProgram program = FounderProgram::original, std::uint16_t uptake_request = 32);
Instr random_instruction(Rng& rng, bool processing = false);

struct Organism {
    EntityId parent{};
    EntityId founder{};
    std::uint64_t born_at{};
    std::uint32_t cell{}, energy{}, pc{}, facing{};
    std::array<std::uint32_t, 8> registers{};
    std::vector<std::uint32_t> memory;
    std::vector<std::uint32_t> stack;
    Genome genome;
    Genome offspring;
    bool operator==(const Organism&) const = default;
};

struct Cell {
    EntityId occupant{};
    std::uint32_t food{}, signal{};
    std::uint32_t r1{}, r2{};
    bool operator==(const Cell&) const = default;
};

struct Ledger {
    std::uint64_t initial{}, admitted{}, rejected{}, dissipated{};
    bool operator==(const Ledger&) const = default;
};

struct ProcessingLedger {
    std::uint64_t admitted_r0{}, rejected_r0{}, admitted_r1{}, rejected_r1{};
    std::uint64_t stage_one_batches{}, stage_two_batches{}, absorbed_r0{};
    bool operator==(const ProcessingLedger&) const = default;
};

struct Counters {
    std::uint64_t births{}, deaths{}, attempts{}, activations{}, instructions{};
    std::uint64_t invalid_edits{}, unaffordable_edits{};
    bool operator==(const Counters&) const = default;
};

enum class InsertionPolicy : std::uint8_t { ordinary, random_block, duplication };
enum class FoodSchedule : std::uint8_t {
    fixed = 0, mixed = 1, yield_sham = 2, mixed_5_11 = 3, yield_sham_5_11 = 4, direct_match_5_11 = 5
};
inline constexpr std::uint64_t food_transition_window = 256;
enum class DivisionOutcome { born, invalid_length, unaffordable };

struct BlockInsertion {
    std::uint32_t before{}, length{}, gap{}, source{}, retained{};
};

struct MutationResult {
    std::optional<BlockInsertion> block;
    std::uint32_t attempts{};
};

MutationResult mutate_offspring(Genome& genome, const WorldConfig& config,
                                InsertionPolicy policy, Rng& rng);

struct InsertionEvent {
    BlockInsertion block;
    std::uint32_t final_length{}, paid{};
    InsertionPolicy policy{};
    DivisionOutcome outcome{};
};

enum class EventKind { birth, death, block_insertion };

struct LifecycleEvent {
    EventKind kind;
    EntityId entity, parent, founder;
    std::uint32_t cell;
    std::optional<InsertionEvent> insertion{};
    bool lifespan_expired{};
};

enum class FeedingAction { absorb, process_r1, process_r2 };

struct FeedingEvent {
    EntityId entity, founder;
    FeedingAction action;
    std::uint32_t requested, input_stock, output_room, amount;
};

class World {
public:
    World(WorldConfig config, std::uint64_t seed, const Genome& founder);
    World(WorldConfig config, std::uint64_t seed, std::span<const Genome> founders);
    void step(std::vector<LifecycleEvent>* events = nullptr, std::vector<FeedingEvent>* feeding = nullptr);
    std::vector<std::uint8_t> checkpoint() const;
    static World restore(std::span<const std::uint8_t> bytes);
    InsertionPolicy insertion_policy() const { return insertion_policy_; }
    void assign_insertion_policy(InsertionPolicy policy);
    void assign_food_schedule(FoodSchedule schedule);

    std::uint64_t tick() const { return tick_; }
    const auto& entities() const { return entities_; }
    const auto& config() const { return config_; }
    const auto& cells() const { return cells_; }
    const Ledger& ledger() const { return ledger_; }
    const ProcessingLedger& processing() const { return processing_; }
    const Counters& counters() const { return counters_; }
    std::uint64_t mutation_state() const { return mutation_.state(); }
    std::uint64_t stored_energy() const;
    bool balanced() const;

private:
    World(WorldConfig config, Rng scheduler, Rng mutation);
    EntityId add_organism(std::uint32_t cell, std::uint32_t energy, EntityId parent,
                          EntityId founder, Genome genome, std::uint64_t born_at);
    std::uint32_t neighbor(std::uint32_t cell, std::uint32_t direction) const;
    bool pay(Organism& organism, std::uint32_t cost);
    std::uint32_t renew(std::uint32_t& stock, std::uint32_t offered);
    bool process(Cell& cell, std::uint8_t recipe, std::uint32_t requested, FeedingEvent* observation);
    bool processing_balanced() const;
    void die(EntityId id, std::vector<LifecycleEvent>* events, bool lifespan_expired = false);
    void execute(EntityId id, Organism& organism, std::vector<LifecycleEvent>* events,
                 std::vector<FeedingEvent>* feeding);
    bool divide(EntityId id, Organism& parent, std::vector<LifecycleEvent>* events);

    WorldConfig config_;
    Rng scheduler_, mutation_;
    std::vector<Cell> cells_;
    std::map<EntityId, Organism> entities_;
    EntityId next_id_{1};
    std::uint64_t tick_{};
    Ledger ledger_;
    ProcessingLedger processing_;
    Counters counters_;
    InsertionPolicy insertion_policy_{InsertionPolicy::ordinary};
    FoodSchedule food_schedule_{FoodSchedule::fixed};
    std::uint64_t food_transition_tick_{};
};

} // namespace ebl
