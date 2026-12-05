#pragma once

#include "ebl/world.hpp"

#include <optional>

namespace ebl::b01 {

inline constexpr std::array<std::uint64_t, 2> arena_seeds{51001, 51002};
inline constexpr std::uint64_t arena_horizon = 256;
inline constexpr std::array challenge_words{
    Instr{Op::nop}, Instr{Op::emit, 4, 1, 0}, Instr{Op::jmp},
};

struct Trial {
    std::uint64_t uptake{};
    std::uint32_t peak_signal{};
    std::uint64_t grandchild_tick{}; // Zero denotes no faithful grandchild.
    std::uint64_t ticks{};
};

struct Phenotype {
    std::array<Trial, arena_seeds.size()> trials;
    bool viable() const;
    bool uptake() const;
    bool emission() const;
};

struct Candidate {
    std::size_t site;
    Instr replacement;
    Phenotype phenotype;
};

struct Assessment {
    Phenotype parent;
    std::vector<Candidate> candidates;
};

enum class EditKind { substitution, insertion, deletion };

struct SampledEdit {
    EditKind kind;
    std::optional<std::size_t> site;
    std::optional<Instr> word;
    std::optional<Phenotype> phenotype;
};

struct SampledAssessment {
    Phenotype parent;
    std::vector<SampledEdit> edits;
};

Assessment assess(const Genome& parent);
SampledAssessment sample_edits(const Genome& parent, std::uint32_t per_operator, Rng& rng);
std::vector<EntityId> sample_entities(const World& world, std::uint32_t count, Rng& rng);
Genome fixture_genome(bool exhausted);

} // namespace ebl::b01
