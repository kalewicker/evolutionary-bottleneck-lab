#pragma once

#include <cstdint>
#include <limits>
#include <stdexcept>

namespace ebl {

inline void checked_add(std::uint64_t& target, std::uint64_t amount) {
    if (amount > std::numeric_limits<std::uint64_t>::max() - target) {
        throw std::overflow_error("counter overflow");
    }
    target += amount;
}

enum class Stream : std::uint64_t {
    initialization = 1, scheduler, mutation, probe_sample, probe_edits, endpoint_common, endpoint_native
};

class Rng {
public:
    struct Snapshot {
        std::uint64_t state;
        std::uint64_t increment;
    };

    // PCG-XSH-RR 64/32 with the reference two-step initialization.
    Rng(std::uint64_t seed, std::uint64_t sequence)
        : increment_((sequence << 1U) | 1U) {
        next();
        state_ += seed;
        next();
    }

    static Rng derived(std::uint64_t seed, Stream stream) {
        const auto domain = static_cast<std::uint64_t>(stream);
        auto mixed = seed + domain * 0x9e3779b97f4a7c15ULL;
        mixed = (mixed ^ (mixed >> 30U)) * 0xbf58476d1ce4e5b9ULL;
        mixed = (mixed ^ (mixed >> 27U)) * 0x94d049bb133111ebULL;
        return Rng(mixed ^ (mixed >> 31U), domain);
    }

    std::uint32_t next() {
        const auto old = state_;
        state_ = old * 6364136223846793005ULL + increment_;
        const auto bits = static_cast<std::uint32_t>(((old >> 18U) ^ old) >> 27U);
        const auto rotation = static_cast<std::uint32_t>(old >> 59U);
        return (bits >> rotation) | (bits << ((0U - rotation) & 31U));
    }

    std::uint32_t bounded(std::uint32_t bound) {
        if (bound == 0) {
            throw std::invalid_argument("zero RNG bound");
        }
        const auto threshold = (std::uint32_t{0} - bound) % bound;
        for (;;) {
            const auto draw = next();
            if (draw >= threshold) {
                return draw % bound;
            }
        }
    }

    std::uint64_t state() const { return state_; }
    Snapshot snapshot() const { return {state_, increment_}; }

    static Rng restore(Snapshot snapshot) {
        if ((snapshot.increment & 1U) == 0) {
            throw std::invalid_argument("invalid PCG increment");
        }
        Rng rng(0, snapshot.increment >> 1U);
        rng.state_ = snapshot.state;
        return rng;
    }

private:
    std::uint64_t state_{};
    std::uint64_t increment_;
};

} // namespace ebl
