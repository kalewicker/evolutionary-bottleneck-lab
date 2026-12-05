#pragma once

#include <optional>

// Return an exit code if this is a checkpoint or replay command.
std::optional<int> replay_command(int argc, char** argv);
