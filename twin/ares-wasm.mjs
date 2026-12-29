// Carga del kernel ARES nativo compilado a WebAssembly. Este archivo no usa APIs
// de Node: el mismo importador atiende paridad headless y el visor del gemelo.
const KINDS = Object.freeze({ frontier: 0, density: 1, ares: 2, adaptive: 3 });
const ALIASES = Object.freeze({ frontera_cercana: 'frontier', densidad_adaptativa: 'density', ares_adaptativo: 'adaptive' });
const POLICY_NAMES = Object.freeze(['frontier', 'density', 'ares', 'adaptive']);
const DEFAULTS = Object.freeze({ lambda: 6, strength: 4, mu_prior: 30, p_prior: 0.08, kits_prior: 0.09, risk: 1, victim_bonus: 0, threshold: 0.08, slope: 700 });
const ADAPTIVE = Object.freeze({ ...DEFAULTS, lambda: 16, mu_prior: 15, p_prior: 0.10, kits_prior: 0.11 });

export async function createAresWasm(bytes, options = {}) {
  const module = bytes instanceof WebAssembly.Module ? bytes : await WebAssembly.compile(bytes);
  const stubs = Object.fromEntries(['fd_close', 'fd_seek', 'fd_write'].map(name => [name, () => 0]));
  const instance = await WebAssembly.instantiate(module, { wasi_snapshot_preview1: { ...stubs, ...(options.imports || {}) } });
  const x = instance.exports;
  if (x._initialize) x._initialize();
  function must(code, what) { if (code !== 0) throw new Error(`ARES WASM: ${what} (${code})`); }
  function evaluate(request) {
    const { state, profile, config } = request;
    x.ares_reset(state.width, state.height, state.start, state.position, state.mission_time || 0);
    for (const cell of state.cells) {
      must(x.ares_push_cell(cell.kind, cell.agenda_value || 0, cell.open_mask || 0, cell.visited ? 1 : 0, cell.blue_visits || 0), 'celda inválida');
    }
    for (const cell of state.visited_order || []) must(x.ares_push_visit(cell), 'visita inválida');
    for (const l of state.lisa_samples || []) must(x.ares_push_lisa(l.observed_value || 0, l.has_victim ? 1 : 0, l.scoring_kits || 0), 'muestra LISA inválida');
    x.ares_set_profile(profile.move_time, profile.kit_time, profile.time_limit, profile.max_victims_per_cell);
    const requested = ALIASES[config.kind] || config.kind;
    const kind = KINDS[requested];
    if (kind === undefined) throw new Error(`política desconocida: ${config.kind}`);
    const supplied = config || {};
    const values = { ...(kind === 3 ? ADAPTIVE : DEFAULTS) };
    for (const key of Object.keys(DEFAULTS)) if (supplied[key] !== undefined) values[key] = supplied[key];
    must(x.ares_set_config(kind, values.lambda, values.strength, values.mu_prior, values.p_prior, values.kits_prior, values.risk, values.victim_bonus, values.threshold, values.slope), 'configuración inválida');
    must(x.ares_evaluate(), 'consulta inválida');
    const found = x.ares_found() === 1;
    const decision = { policy: POLICY_NAMES[kind], found, feasible_candidates: x.ares_feasible_candidates() };
    if (found) {
      const len = x.ares_path_length();
      const path = Array.from({ length: len }, (_, i) => x.ares_path_at(i));
      decision.selected = {
        u: x.ares_target(), via: x.ares_via(), path, steps: x.ares_steps(),
        travel_cost: x.ares_travel_cost(), return_cost: x.ares_return_cost(),
        expected_extra_service: x.ares_expected_extra_service(), worst_extra_service: x.ares_worst_extra_service(),
        feasible: x.ares_feasible() === 1, observable_value: x.ares_observable_value(), blue_loss: x.ares_blue_loss(),
      };
      Object.assign(decision, { net_value: x.ares_net_value(), expected_service: x.ares_expected_service(), expected_time: x.ares_expected_time(), objective: x.ares_objective(), adaptive_alpha: x.ares_adaptive_alpha() });
    }
    const routeLength = x.ares_exit_route_length();
    const exit = {
      route_found: x.ares_exit_route_found() === 1, within_time: x.ares_exit_within_time() === 1,
      travel_time: x.ares_exit_travel_time(), finish_time: x.ares_exit_finish_time(),
      route: Array.from({ length: routeLength }, (_, i) => x.ares_exit_route_at(i)),
    };
    return { decision, exit };
  }
  return { evaluate, memory: x.memory };
}
