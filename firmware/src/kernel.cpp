#include "ares/kernel.hpp"

#include <algorithm>
#include <functional>
#include <optional>
#include <queue>
#include <stdexcept>
#include <utility>

namespace magata::ares {
namespace {

constexpr double kEps = 1e-12;

std::uint32_t neighbor(std::uint32_t v, int d, std::uint32_t width) {
  if (d == 0) return v - width;
  if (d == 1) return v + 1;
  if (d == 2) return v + width;
  return v - 1;
}

bool is_blue(const ObservedCell& c) { return c.kind == TileKind::Blue; }
bool is_black(const ObservedCell& c) { return c.kind == TileKind::Black; }
bool is_plain(const ObservedCell& c) { return c.kind == TileKind::Normal; }

void validate(const ObservedState& state) {
  if (state.width == 0 || state.height == 0) throw std::invalid_argument("mapa observado vacío");
  const std::size_t n = static_cast<std::size_t>(state.width) * state.height;
  if (state.cells.size() != n) throw std::invalid_argument("celdas no coinciden con W*H");
  if (state.start >= n || state.position >= n) throw std::invalid_argument("índice fuera del grafo");
  for (std::uint32_t u : state.visited_order) if (u >= n) throw std::invalid_argument("orden de visita fuera del grafo");
}

double entry_cost(const ObservedCell& c, const Profile& profile) {
  return profile.move_time + (is_blue(c) ? kDwellSeconds : 0.0);
}

double blue_value(int visits) {
  if (visits <= 1) return 50.0;
  if (visits == 2) return 20.0;
  if (visits == 3) return 10.0;
  return 0.0;
}

struct Tree {
  std::vector<double> dist;
  std::vector<int> parent;
};

// Dijkstra forward del banco: sale de src y sólo entra a nodos ya visitados,
// no negros. La holgura 1e-12 para actualizar reproduce el oráculo.
Tree from_position(const ObservedState& state, const Profile& profile) {
  const std::size_t n = state.cells.size();
  Tree tree{std::vector<double>(n, kInfinity), std::vector<int>(n, -1)};
  using Item = std::pair<double, std::uint32_t>;
  std::priority_queue<Item, std::vector<Item>, std::greater<Item>> pq;
  tree.dist[state.position] = 0.0;
  pq.emplace(0.0, state.position);
  while (!pq.empty()) {
    const auto [dv, v] = pq.top(); pq.pop();
    if (dv > tree.dist[v] + kEps) continue;
    for (int d = 0; d < 4; ++d) {
      if (!((state.cells[v].open_mask >> d) & 1u)) continue;
      const std::uint32_t u = neighbor(v, d, state.width);
      if (u >= n || !state.cells[u].visited || is_black(state.cells[u])) continue;
      const double nd = dv + entry_cost(state.cells[u], profile);
      if (nd + kEps < tree.dist[u]) {
        tree.dist[u] = nd;
        tree.parent[u] = static_cast<int>(v);
        pq.emplace(nd, u);
      }
    }
  }
  return tree;
}

// Dijkstra inverso hacia start: ds[x] es el coste de x→start y cada arista
// original x→y paga la entrada a y. Incluye las azules revisitadas en tránsito.
std::vector<double> to_start(const ObservedState& state, const Profile& profile) {
  const std::size_t n = state.cells.size();
  std::vector<double> ds(n, kInfinity);
  using Item = std::pair<double, std::uint32_t>;
  std::priority_queue<Item, std::vector<Item>, std::greater<Item>> pq;
  ds[state.start] = 0.0;
  pq.emplace(0.0, state.start);
  while (!pq.empty()) {
    const auto [dv, y] = pq.top(); pq.pop();
    if (dv > ds[y] + kEps) continue;
    const double wxy = entry_cost(state.cells[y], profile);
    for (int d = 0; d < 4; ++d) {
      if (!((state.cells[y].open_mask >> d) & 1u)) continue;
      const std::uint32_t x = neighbor(y, d, state.width);
      if (x >= n || !state.cells[x].visited || is_black(state.cells[x])) continue;
      const double nd = dv + wxy;
      if (nd + kEps < ds[x]) {
        ds[x] = nd;
        pq.emplace(nd, x);
      }
    }
  }
  return ds;
}

std::vector<std::uint32_t> reconstruct(const Tree& tree, std::uint32_t src, std::uint32_t dst) {
  if (dst == src) return {};
  std::vector<std::uint32_t> reversed;
  int x = static_cast<int>(dst);
  while (x != static_cast<int>(src)) {
    reversed.push_back(static_cast<std::uint32_t>(x));
    x = tree.parent[static_cast<std::size_t>(x)];
    if (x < 0) throw std::logic_error("camino inalcanzable");
  }
  std::reverse(reversed.begin(), reversed.end());
  return reversed;
}

double blue_loss(const ObservedState& state, const std::vector<std::uint32_t>& path) {
  double loss = 0.0;
  for (std::uint32_t u : path) {
    const ObservedCell& c = state.cells[u];
    if (is_blue(c) && c.visited) {
      const int visits = static_cast<int>(c.blue_visits);
      loss += blue_value(visits) - blue_value(visits + 1);
    }
  }
  return loss;
}

// Construcción idéntica a SimuladorNormativo.candidatos(), pero sobre snapshot.
std::vector<Candidate> candidates(const ObservedState& state, const Profile& profile) {
  const std::size_t n = state.cells.size();
  const Tree from = from_position(state, profile);
  const std::vector<double> ds = to_start(state, profile);
  std::vector<std::optional<Candidate>> by_cell(n);
  for (std::uint32_t v : state.visited_order) {
    if (!state.cells[v].visited || from.dist[v] == kInfinity || is_black(state.cells[v])) continue;
    for (int d = 0; d < 4; ++d) {
      if (!((state.cells[v].open_mask >> d) & 1u)) continue;
      const std::uint32_t u = neighbor(v, d, state.width);
      if (u >= n || state.cells[u].visited || is_black(state.cells[u])) continue;
      const ObservedCell& target = state.cells[u];
      std::vector<std::uint32_t> path = reconstruct(from, state.position, v);
      path.push_back(u);
      const double travel = from.dist[v] + entry_cost(target, profile) + state.pending_kit_cost;
      if (by_cell[u].has_value() && by_cell[u]->travel_cost <= travel + kEps) continue;

      double back = kInfinity;
      for (int d2 = 0; d2 < 4; ++d2) {
        if (!((target.open_mask >> d2) & 1u)) continue;
        const std::uint32_t y = neighbor(u, d2, state.width);
        if (y < n && state.cells[y].visited && !is_black(state.cells[y])) {
          back = std::min(back, entry_cost(state.cells[y], profile) + ds[y]);
        }
      }
      double worst = 0.0;
      double observable = 0.0;
      if (is_blue(target)) {
        observable = 50.0;
      } else if (is_plain(target)) {
        worst = kDwellSeconds + 2.0 * static_cast<double>(profile.max_victims_per_cell) * profile.kit_time;
      } else {
        observable = target.agenda_value;
      }
      const double loss = blue_loss(state, path);
      const double worst_time = travel + worst + back + kDwellSeconds;
      const bool feasible = back < kInfinity && state.mission_time + worst_time <= profile.time_limit + 1e-9;
      Candidate c;
      c.u = u; c.via = v; c.path = std::move(path);
      c.steps = static_cast<std::uint32_t>(c.path.size());
      c.travel_cost = travel; c.return_cost = back;
      c.worst_extra_service = worst; c.feasible = feasible;
      c.observable_value = observable; c.blue_loss = loss;
      by_cell[u] = std::move(c);
    }
  }
  std::vector<Candidate> out;
  for (auto& c : by_cell) if (c.has_value()) out.push_back(std::move(*c));
  return out; // ya ordenado por índice u ascendente
}

struct Score {
  double objective = 0.0;
  double travel = 0.0;
  double comparison_value = 0.0;
};

bool better(const Score& a, const Score& b) {
  // Todas las claves Python son (-mérito, costo_ida, -valor, u). El recorrido
  // ya es ascendente por u, por lo que un empate exacto conserva el primero.
  if (a.objective != b.objective) return a.objective > b.objective;
  if (a.travel != b.travel) return a.travel < b.travel;
  if (a.comparison_value != b.comparison_value) return a.comparison_value > b.comparison_value;
  return false;
}

} // namespace

bool valid_tile_id(int id) { return id >= static_cast<int>(TileKind::Unknown) && id <= static_cast<int>(TileKind::Obstacle); }

std::string policy_id(PolicyConfig config) {
  switch (config.kind) {
    case PolicyKind::Frontier: return "frontera_cercana";
    case PolicyKind::Density: return "densidad_adaptativa";
    case PolicyKind::Adaptive: return "ares_adaptativo";
    default: return "ares";
  }
}

LisaPosterior infer_plain_cells(const ObservedState& state, const Profile& profile, const PolicyConfig& config) {
  LisaPosterior p;
  for (const LisaObservation& s : state.lisa_samples) {
    ++p.count;
    if (s.has_victim) ++p.with_victim;
    p.observed_value += s.observed_value;
    p.scoring_kits += s.scoring_kits;
  }
  const double w = config.strength;
  const double denominator = w + static_cast<double>(p.count);
  p.mu = (w * config.mu_prior + p.observed_value) / denominator;
  p.probability = (w * config.p_prior + static_cast<double>(p.with_victim)) / denominator;
  p.kits_per_plain = (w * config.kits_prior + p.scoring_kits) / denominator;
  p.expected_service = p.probability * kDwellSeconds + p.kits_per_plain * profile.kit_time;
  return p;
}

Decision plan_next(const ObservedState& state, const Profile& profile, const PolicyConfig& config) {
  validate(state);
  if (config.kind == PolicyKind::Ares && config.lambda < 0.0) throw std::invalid_argument("lambda negativa");
  if (config.kind == PolicyKind::Adaptive && config.lambda < 0.0) throw std::invalid_argument("lambda negativa");
  Decision decision;
  const std::vector<Candidate> all = candidates(state, profile);
  std::optional<Candidate> selected;
  Score selected_score;
  // En el oráculo la estadística sólo se construye después de comprobar que
  // existe al menos un candidato factible; no afecta alpha si la lista está vacía.
  LisaPosterior posterior;
  double alpha = 50.0;
  bool first = true;
  for (const Candidate& base : all) {
    if (!base.feasible) continue;
    if (first) {
      posterior = infer_plain_cells(state, profile, config);
      if (config.kind == PolicyKind::Adaptive) {
        alpha = std::clamp(50.0 - config.slope * std::max(0.0, posterior.probability - config.threshold), 0.0, 50.0);
      }
    }
    ++decision.feasible_candidates;
    Candidate c = base;
    double value = c.observable_value;
    double service = 0.0;
    double net = 0.0;
    double objective = 0.0;
    Score score;
    if (config.kind == PolicyKind::Frontier) {
      score = Score{-c.travel_cost, c.travel_cost, c.observable_value};
      if (first || better(score, selected_score)) { selected_score = score; selected = c; }
    } else {
      const bool plain = is_plain(state.cells[c.u]);
      if (config.kind == PolicyKind::Density) {
        value = plain ? posterior.mu : c.observable_value;
        service = plain ? posterior.expected_service : 0.0;
        net = value - c.blue_loss;
        const double time = c.travel_cost + service;
        objective = net / std::max(time, 1e-9);
        score = Score{objective, c.travel_cost, value};
      } else if (config.kind == PolicyKind::Ares) {
        value = plain ? posterior.mu + config.victim_bonus * posterior.probability : c.observable_value;
        service = plain ? posterior.expected_service : 0.0;
        net = value - config.risk * c.blue_loss;
        const double time = c.travel_cost + service;
        objective = net - config.lambda * time;
        score = Score{objective, c.travel_cost, net};
      } else {
        if (plain) { value = posterior.mu; service = posterior.expected_service; }
        else if (is_blue(state.cells[c.u])) { value = alpha; service = 0.0; }
        else { value = c.observable_value; service = 0.0; }
        net = value - c.blue_loss;
        const double time = c.travel_cost + service;
        objective = net - config.lambda * time;
        score = Score{objective, c.travel_cost, net};
      }
      if (first || better(score, selected_score)) {
        selected_score = score; selected = std::move(c);
        decision.net_value = net; decision.expected_service = service;
        decision.expected_time = selected->travel_cost + service; decision.objective = objective;
      }
    }
    first = false;
  }
  if (selected.has_value()) {
    decision.found = true;
    decision.selected = std::move(*selected);
    decision.adaptive_alpha = alpha;
    if (config.kind == PolicyKind::Frontier) {
      decision.net_value = decision.selected.observable_value;
      decision.expected_service = 0.0;
      decision.expected_time = decision.selected.travel_cost;
      decision.objective = -decision.selected.travel_cost;
    }
  }
  return decision;
}

ExitPlan plan_exit(const ObservedState& state, const Profile& profile) {
  validate(state);
  ExitPlan out;
  if (state.position == state.start) {
    out.route_found = true;
  } else {
    const Tree from = from_position(state, profile);
    if (from.dist[state.start] == kInfinity) return out;
    out.route_found = true;
    out.route = reconstruct(from, state.position, state.start);
    out.travel_time = from.dist[state.start] + (out.route.empty() ? 0.0 : state.pending_kit_cost);
  }
  out.finish_time = state.mission_time + out.travel_time + kDwellSeconds;
  out.within_time = out.finish_time <= profile.time_limit + 1e-9;
  return out;
}

} // namespace magata::ares
