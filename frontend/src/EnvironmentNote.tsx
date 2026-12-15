export type EnvironmentStatus = {
  demo?: boolean;
  test_environment?: boolean;
  portfolio_simulation?: boolean;
};

export function EnvironmentNote({ environment }: { environment?: EnvironmentStatus }) {
  if (environment?.portfolio_simulation && !environment.demo && !environment.test_environment) {
    return <small className="environment-note">PORTFOLIO · MÔ PHỎNG · Không thanh toán hoặc giao hàng thương mại</small>;
  }
  if (!environment?.demo && !environment?.test_environment) return null;
  const name = environment.demo ? "DEMO" : "TEST";
  return <small className="environment-note">Môi trường {name} · Giá/tồn và đơn mô phỏng · Không thu tiền</small>;
}
