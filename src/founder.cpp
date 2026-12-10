#include "ebl/world.hpp"

#include <map>
#include <stdexcept>
#include <string_view>

namespace ebl {

Genome replication_founder(FounderProgram program, std::uint16_t uptake_request) {
    Genome code;
    std::map<std::string_view, std::size_t> labels;
    std::vector<std::pair<std::size_t, std::string_view>> branches;
    const auto label = [&](std::string_view name) { labels.emplace(name, code.size()); };
    const auto add = [&](Op op, std::uint8_t a = 0, std::uint8_t b = 0, std::uint8_t c = 0) {
        code.push_back({op, a, b, c});
    };
    const auto branch = [&](Op op, std::string_view destination, std::uint8_t reg = 0) {
        branches.emplace_back(code.size(), destination);
        add(op, reg);
    };
    const bool shared = program == FounderProgram::shared_processor ||
                        program == FounderProgram::shared_bypass || program == FounderProgram::shared_mask;
    const auto absorb = [&] { add(Op::absorb, 0, 1); };
    const auto convert = [&](Op op) {
        add(op, 0, 0, 1);
        add(op, 0, 0, 2);
    };
    const auto feed = [&] {
        if (shared) {
            branch(Op::call, "acquire");
            return;
        }
        if (program == FounderProgram::processor || program == FounderProgram::processing_sham) {
            const auto op = program == FounderProgram::processor ? Op::process : Op::nop;
            convert(op);
        }
        absorb();
    };

    add(Op::li, 0, static_cast<std::uint8_t>(uptake_request >> 8U), static_cast<std::uint8_t>(uptake_request));
    add(Op::li, 4, 0, 1);
    add(Op::sense, 3, 0, 4); // Self genome length.
    if (program == FounderProgram::foraging) {
        label("seek");
        add(Op::li, 6); // Start facing north.
        label("check_food");
        add(Op::sense, 5); // Food in the current cell.
        branch(Op::jnz, "reset", 5);
        add(Op::turn, 6);
        add(Op::move);
        add(Op::sub, 6, 4, 6); // Alternate north and east, including after blocked moves.
        branch(Op::jmp, "check_food");
    }
    label("reset");
    add(Op::li, 2);
    label("copy_loop");
    feed();
    add(Op::copy, 2);
    branch(Op::jnz, "advance_index", 7);
    branch(Op::jmp, "copy_loop");
    label("advance_index");
    add(Op::add, 2, 2, 4);
    add(Op::cmp, 5, 2, 3);
    branch(Op::jnz, "divide", 5);
    branch(Op::jmp, "copy_loop");
    label("divide");
    feed();
    add(Op::divide);
    branch(Op::jnz, program == FounderProgram::foraging ? "seek" : "reset", 7);
    add(Op::add, 6, 6, 4);
    add(Op::turn, 6);
    add(Op::move);
    branch(Op::jmp, "divide");

    if (shared) {
        label("acquire");
        add(Op::li, 5, 0, program == FounderProgram::shared_bypass ? 1 : 0);
        branch(Op::jnz, "take_food", 5);
        convert(program == FounderProgram::shared_mask ? Op::nop : Op::process);
        label("take_food");
        absorb();
        add(Op::ret);
    }

    for (const auto& [source, target] : branches) {
        const auto offset = static_cast<std::int64_t>(labels.at(target)) -
                            static_cast<std::int64_t>(source);
        if (offset < -32768 || offset > 32767) {
            throw std::logic_error("founder branch displacement out of range");
        }
        const auto encoded = static_cast<std::uint16_t>(offset);
        code[source].b = static_cast<std::uint8_t>(encoded >> 8U);
        code[source].c = static_cast<std::uint8_t>(encoded);
    }
    return code;
}

} // namespace ebl
