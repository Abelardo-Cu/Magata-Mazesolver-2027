// Magata Mazesolver 2027 — ARES v2 sobre observaciones, no sobre el mundo.
// Puerto de referencia C++17 del kernel del banco normativo Python.
// Entrada: grafo ya observado, libro interno y parámetros. No hay consultas al juez.
#pragma once

#include <cstddef>
#include <cstdint>
#include <limits>
#include <string>
#include <vector>

namespace magata::ares {

constexpr double kDwellSeconds = 5.0; // [R] espera azul / patrón / salida
constexpr double kInfinity = std::numeric_limits<double>::infinity();

enum class TileKind : std::uint8_t {
  Unknown = 0, Normal, Start, Blue, Silver, Black, Red, Bump, Ramp, Stairs, Hazard, Obstacle
};

enum class PolicyKind : std::uint8_t { Frontier, Density, Ares, Adaptive };

// Los parámetros son los del banco O; no son mediciones del robot físico.
struct PolicyConfig {
  PolicyKind kind = PolicyKind::Ares;
  double lambda = 6.0;
  double strength = 4.0;
  double mu_prior = 30.0;
  double p_prior = 0.08;
  double kits_prior = 0.09;
  double risk = 1.0;
  double victim_bonus = 0.0;
  double threshold = 0.08;
  double slope = 700.0;

  static PolicyConfig frontier() { PolicyConfig c; c.kind = PolicyKind::Frontier; return c; }
  static PolicyConfig density() { PolicyConfig c; c.kind = PolicyKind::Density; return c; }
  static PolicyConfig ares(double lambda = 6.0) { PolicyConfig c; c.kind = PolicyKind::Ares; c.lambda = lambda; return c; }
  static PolicyConfig adaptive() {
    PolicyConfig c; c.kind = PolicyKind::Adaptive; c.lambda = 16.0; c.mu_prior = 15.0;
    c.p_prior = 0.10; c.kits_prior = 0.11; return c;
  }
};

// Una lisa ya visitada: sólo valor/estado observados por el juez en O o beliefs en G.
struct LisaObservation {
  double observed_value = 0.0;
  bool has_victim = false;
  double scoring_kits = 0.0;
};

// El adaptador O rellena agenda_value con el valor observable del banco.
// El adaptador G debe construir agenda_value a partir de creencias; nunca del juez.
struct ObservedCell {
  TileKind kind = TileKind::Unknown;
  double agenda_value = 0.0;
  std::uint8_t open_mask = 0; // bit d: arista abierta; d=0 N,1 E,2 S,3 O
  bool visited = false;
  std::uint32_t blue_visits = 0;
};

struct ObservedState {
  std::uint32_t width = 0;
  std::uint32_t height = 0;
  std::uint32_t start = 0;
  std::uint32_t position = 0;
  std::vector<ObservedCell> cells; // W*H; en G sólo se consultan celdas observadas
  std::vector<std::uint32_t> visited_order;
  std::vector<LisaObservation> lisa_samples; // sólo lisas visitadas
  double mission_time = 0.0;
  double pending_kit_cost = 0.0;
};

// Parámetros del perfil de ejecución. En O toman los valores del banco.
struct Profile {
  double move_time = 1.0;
  double kit_time = 1.0;
  double time_limit = 480.0;
  std::uint32_t max_victims_per_cell = 3; // cota de diseño, no un dato de la celda
};

struct LisaPosterior {
  std::uint32_t count = 0;
  std::uint32_t with_victim = 0;
  double observed_value = 0.0;
  double scoring_kits = 0.0;
  double mu = 0.0;
  double probability = 0.0;
  double kits_per_plain = 0.0;
  double expected_service = 0.0;
};

// Agenda de una frontera, no una orden motora. Campos con los mismos nombres y
// significado que CandidatoNormativo del oráculo Python.
struct Candidate {
  std::uint32_t u = 0;
  std::uint32_t via = 0;
  std::vector<std::uint32_t> path;
  std::uint32_t steps = 0;
  double travel_cost = 0.0;
  double return_cost = 0.0;
  double expected_extra_service = 0.0;
  double worst_extra_service = 0.0;
  bool feasible = false;
  double observable_value = 0.0;
  double blue_loss = 0.0;
};

struct Decision {
  bool found = false;
  Candidate selected;
  double net_value = 0.0;
  double expected_service = 0.0;
  double expected_time = 0.0;
  double objective = 0.0; // índice ARES; densidad si Density; -costo en Frontier
  double adaptive_alpha = 50.0; // telemetría; no modifica premios oficiales
  std::size_t feasible_candidates = 0;
};

// Ruta de regreso tentativa. El firmware de aplicación aún debe validar física,
// tiempo, quietud y confirmación del juez; esto no adjudica el bonus de salida.
struct ExitPlan {
  bool route_found = false;
  bool within_time = false;
  std::vector<std::uint32_t> route;
  double travel_time = 0.0;
  double finish_time = 0.0;
};

LisaPosterior infer_plain_cells(const ObservedState& state, const Profile& profile, const PolicyConfig& config);
Decision plan_next(const ObservedState& state, const Profile& profile, const PolicyConfig& config);
ExitPlan plan_exit(const ObservedState& state, const Profile& profile);
std::string policy_id(PolicyConfig config);
bool valid_tile_id(int id);

} // namespace magata::ares
