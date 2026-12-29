// ABI C del kernel ARES para el laboratorio visual. El kernel recibe sólo la
// observación construida por el controlador; no conoce el mapa oculto ni el juez.
#include <ares/kernel.hpp>
#include <cstdint>
#include <cstdlib>
#include <cstring>

using namespace magata::ares;

namespace {
ObservedState g_state;
Profile g_profile;
PolicyConfig g_config;
Decision g_decision;
ExitPlan g_exit;
bool g_ok = false;

#define ARES_API(ret, name) extern "C" __attribute__((export_name(#name))) ret name

// La libc++ de Zig/WASI se distribuye sin desenrollado de excepciones. El
// contrato válido no lanza; una precondición rota se convierte en trampa wasm
// controlada, nunca en una decisión inventada.
extern "C" void* __cxa_allocate_exception(std::size_t) { std::abort(); }
extern "C" void __cxa_throw(void*, void*, void (*)(void*)) { std::abort(); }

ARES_API(void, ares_reset)(std::uint32_t width, std::uint32_t height, std::uint32_t start,
                         std::uint32_t position, double mission_time) {
  g_state = ObservedState{};
  g_state.width = width; g_state.height = height; g_state.start = start;
  g_state.position = position; g_state.mission_time = mission_time;
  g_ok = false;
}

ARES_API(int, ares_push_cell)(std::uint32_t kind, double agenda_value, std::uint32_t open_mask,
                             std::uint32_t visited, std::uint32_t blue_visits) {
  if (kind > static_cast<std::uint32_t>(TileKind::Obstacle)) return 1;
  ObservedCell c; c.kind = static_cast<TileKind>(kind); c.agenda_value = agenda_value;
  c.open_mask = static_cast<std::uint8_t>(open_mask); c.visited = visited != 0;
  c.blue_visits = blue_visits;
  g_state.cells.push_back(c);
  return 0;
}

ARES_API(int, ares_push_visit)(std::uint32_t cell) {
  g_state.visited_order.push_back(cell);
  return 0;
}

ARES_API(int, ares_push_lisa)(double observed_value, std::uint32_t has_victim, double scoring_kits) {
  g_state.lisa_samples.push_back({observed_value, has_victim != 0, scoring_kits});
  return 0;
}

ARES_API(void, ares_set_profile)(double move_time, double kit_time, double time_limit,
                               std::uint32_t max_victims_per_cell) {
  g_profile.move_time = move_time; g_profile.kit_time = kit_time; g_profile.time_limit = time_limit;
  g_profile.max_victims_per_cell = max_victims_per_cell;
}

ARES_API(int, ares_set_config)(std::uint32_t kind, double lambda, double strength, double mu_prior,
                              double p_prior, double kits_prior, double risk, double victim_bonus,
                              double threshold, double slope) {
  if (kind > static_cast<std::uint32_t>(PolicyKind::Adaptive)) return 1;
  if (kind == static_cast<std::uint32_t>(PolicyKind::Adaptive)) g_config = PolicyConfig::adaptive();
  else { g_config = PolicyConfig{}; g_config.kind = static_cast<PolicyKind>(kind); }
  g_config.lambda = lambda; g_config.strength = strength; g_config.mu_prior = mu_prior;
  g_config.p_prior = p_prior; g_config.kits_prior = kits_prior; g_config.risk = risk;
  g_config.victim_bonus = victim_bonus; g_config.threshold = threshold; g_config.slope = slope;
  return 0;
}

// Devuelve 0 si ambas consultas terminaron. La acción y el regreso son consultas
// separadas, como en el host normativo; el llamador decide cuándo regresar.
ARES_API(int, ares_evaluate)() {
  g_ok = false;
  g_decision = plan_next(g_state, g_profile, g_config);
  g_exit = plan_exit(g_state, g_profile);
  g_ok = true; return 0;
}

ARES_API(int, ares_found)() { return g_ok && g_decision.found ? 1 : 0; }
ARES_API(std::uint32_t, ares_target)() { return g_decision.selected.u; }
ARES_API(std::uint32_t, ares_via)() { return g_decision.selected.via; }
ARES_API(std::uint32_t, ares_steps)() { return g_decision.selected.steps; }
ARES_API(std::uint32_t, ares_path_length)() { return static_cast<std::uint32_t>(g_decision.selected.path.size()); }
ARES_API(std::uint32_t, ares_path_at)(std::uint32_t i) { return g_decision.selected.path.at(i); }
ARES_API(double, ares_travel_cost)() { return g_decision.selected.travel_cost; }
ARES_API(double, ares_return_cost)() { return g_decision.selected.return_cost; }
ARES_API(double, ares_expected_extra_service)() { return g_decision.selected.expected_extra_service; }
ARES_API(double, ares_worst_extra_service)() { return g_decision.selected.worst_extra_service; }
ARES_API(int, ares_feasible)() { return g_decision.selected.feasible ? 1 : 0; }
ARES_API(double, ares_observable_value)() { return g_decision.selected.observable_value; }
ARES_API(double, ares_blue_loss)() { return g_decision.selected.blue_loss; }
ARES_API(double, ares_net_value)() { return g_decision.net_value; }
ARES_API(double, ares_expected_service)() { return g_decision.expected_service; }
ARES_API(double, ares_expected_time)() { return g_decision.expected_time; }
ARES_API(double, ares_objective)() { return g_decision.objective; }
ARES_API(double, ares_adaptive_alpha)() { return g_decision.adaptive_alpha; }
ARES_API(std::uint32_t, ares_feasible_candidates)() { return static_cast<std::uint32_t>(g_decision.feasible_candidates); }
ARES_API(int, ares_exit_route_found)() { return g_exit.route_found ? 1 : 0; }
ARES_API(int, ares_exit_within_time)() { return g_exit.within_time ? 1 : 0; }
ARES_API(double, ares_exit_travel_time)() { return g_exit.travel_time; }
ARES_API(double, ares_exit_finish_time)() { return g_exit.finish_time; }
ARES_API(std::uint32_t, ares_exit_route_length)() { return static_cast<std::uint32_t>(g_exit.route.size()); }
ARES_API(std::uint32_t, ares_exit_route_at)(std::uint32_t i) { return g_exit.route.at(i); }
} // namespace
