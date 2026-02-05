CREATE TABLE IF NOT EXISTS mr.var_results (
  id SERIAL PRIMARY KEY,
  asof_date DATE NOT NULL,
  horizon_days INTEGER NOT NULL,
  confidence DOUBLE PRECISION NOT NULL,
  portfolio_value DOUBLE PRECISION NOT NULL,
  var_value DOUBLE PRECISION NOT NULL,
  method TEXT NOT NULL,
  simulation_count INTEGER NOT NULL,
  symbols JSONB NOT NULL,
  weights JSONB NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_var_results_asof
  ON mr.var_results (asof_date);
