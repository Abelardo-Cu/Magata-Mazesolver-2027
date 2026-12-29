// Arnés de host: evalúa snapshots observados y emite una decisión ARES por línea.
// No conoce Python, la planta, el juez ni el mapa oculto.
#include "ares/kernel.hpp"
#include "json_lite.hpp"

#include <iomanip>
#include <iostream>
#include <locale>
#include <stdexcept>
#include <string>

using magata::ares::Decision;
using magata::ares::ExitPlan;
using magata::ares::ObservedState;
using magata::ares::PolicyConfig;
using magata::ares::Profile;
using jsonlite::Value;

namespace {

PolicyConfig read_config(const Value& o) {
  PolicyConfig c;
  const std::string kind = o.at("kind").string();
  if (kind == "frontier" || kind == "frontera_cercana") c.kind = magata::ares::PolicyKind::Frontier;
  else if (kind == "density" || kind == "densidad_adaptativa") c.kind = magata::ares::PolicyKind::Density;
  else if (kind == "ares") c.kind = magata::ares::PolicyKind::Ares;
  else if (kind == "adaptive" || kind == "ares_adaptativo") {
    c = magata::ares::PolicyConfig::adaptive(); // lambda16, mu15, p.10, kits.11
  }
  else throw std::runtime_error("política desconocida: " + kind);
  auto load = [&](const char* key, double& field) { if (o.object().count(key)) field = o.at(key).number(); };
  load("lambda", c.lambda); load("strength", c.strength); load("mu_prior", c.mu_prior);
  load("p_prior", c.p_prior); load("kits_prior", c.kits_prior); load("risk", c.risk);
  load("victim_bonus", c.victim_bonus); load("threshold", c.threshold); load("slope", c.slope);
  return c;
}

Profile read_profile(const Value& o) {
  Profile p;
  p.move_time = o.at("move_time").number(); p.kit_time = o.at("kit_time").number();
  p.time_limit = o.at("time_limit").number(); p.max_victims_per_cell = static_cast<std::uint32_t>(o.at("max_victims_per_cell").integer());
  return p;
}

ObservedState read_state(const Value& o) {
  ObservedState s;
  s.width = static_cast<std::uint32_t>(o.at("width").integer());
  s.height = static_cast<std::uint32_t>(o.at("height").integer());
  s.start = static_cast<std::uint32_t>(o.at("start").integer());
  s.position = static_cast<std::uint32_t>(o.at("position").integer());
  s.mission_time = o.at("mission_time").number();
  s.pending_kit_cost = o.at("pending_kit_cost").number();
  const auto& cells = o.at("cells").array();
  s.cells.resize(cells.size());
  for (std::size_t i = 0; i < s.cells.size(); ++i) {
    const Value& row = cells[i];
    const int id = static_cast<int>(row.at("kind").integer());
    if (!magata::ares::valid_tile_id(id)) throw std::runtime_error("tipo de celda desconocido");
    auto& c = s.cells[i]; c.kind = static_cast<magata::ares::TileKind>(id);
    c.agenda_value = row.at("agenda_value").number();
    c.open_mask = static_cast<std::uint8_t>(row.at("open_mask").integer());
    c.visited = row.at("visited").boolean();
    c.blue_visits = static_cast<std::uint32_t>(row.at("blue_visits").integer());
  }
  for (const Value& v : o.at("visited_order").array()) s.visited_order.push_back(static_cast<std::uint32_t>(v.integer()));
  for (const Value& v : o.at("lisa_samples").array()) {
    magata::ares::LisaObservation obs; obs.observed_value = v.at("observed_value").number();
    obs.has_victim = v.at("has_victim").boolean(); obs.scoring_kits = v.at("scoring_kits").number();
    s.lisa_samples.push_back(obs);
  }
  return s;
}

} // namespace

int main() {
  try {
    std::ios::sync_with_stdio(false); std::cin.tie(nullptr); std::locale::global(std::locale::classic());
    std::cout << std::setprecision(17);
    std::string line; std::size_t count = 0;
    while (std::getline(std::cin, line)) {
      if (line.find_first_not_of(" \t\r\n") == std::string::npos) continue;
      const Value root = jsonlite::parse(line);
      const ObservedState state = read_state(root.at("state"));
      const Profile profile = read_profile(root.at("profile"));
      const PolicyConfig config = read_config(root.at("config"));
      const Decision decision = magata::ares::plan_next(state, profile, config);
      const ExitPlan exit = magata::ares::plan_exit(state, profile);
      std::cout << "{\"id\":\"" << root.at("id").string() << "\",\"decision\":";
      {
        const Decision& d = decision; const std::string policy = magata::ares::policy_id(config);
        std::cout << "{\"policy\":\"" << policy << "\",\"found\":" << (d.found ? "true" : "false") << ",\"feasible_candidates\":" << d.feasible_candidates;
        if (d.found) {
          const auto& c = d.selected;
          std::cout << ",\"selected\":{\"u\":" << c.u << ",\"via\":" << c.via << ",\"path\":[";
          for (std::size_t i = 0; i < c.path.size(); ++i) { if (i) std::cout << ','; std::cout << c.path[i]; }
          std::cout << "],\"steps\":" << c.steps << ",\"travel_cost\":" << c.travel_cost << ",\"return_cost\":" << c.return_cost
                    << ",\"expected_extra_service\":" << c.expected_extra_service << ",\"worst_extra_service\":" << c.worst_extra_service
                    << ",\"feasible\":" << (c.feasible ? "true" : "false") << ",\"observable_value\":" << c.observable_value
                    << ",\"blue_loss\":" << c.blue_loss << "},\"net_value\":" << d.net_value << ",\"expected_service\":" << d.expected_service
                    << ",\"expected_time\":" << d.expected_time << ",\"objective\":" << d.objective << ",\"adaptive_alpha\":" << d.adaptive_alpha;
        }
        std::cout << "},\"exit\":{\"route_found\":" << (exit.route_found ? "true" : "false") << ",\"within_time\":" << (exit.within_time ? "true" : "false")
                  << ",\"travel_time\":" << exit.travel_time << ",\"finish_time\":" << exit.finish_time << ",\"route\":[";
        for (std::size_t i = 0; i < exit.route.size(); ++i) { if (i) std::cout << ','; std::cout << exit.route[i]; }
        std::cout << "]}}\n";
      }
      ++count;
    }
    if (count == 0) { std::cerr << "sin snapshots en stdin\n"; return 2; }
    return 0;
  } catch (const std::exception& e) { std::cerr << "ares_host: " << e.what() << "\n"; return 1; }
}
