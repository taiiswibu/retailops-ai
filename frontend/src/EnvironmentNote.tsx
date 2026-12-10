export type EnvironmentStatus = {
  demo?: boolean;
  test_environment?: boolean;
};

export function EnvironmentNote({ environment }: { environment?: EnvironmentStatus }) {
  if (!environment?.demo && !environment?.test_environment) return null;
  const name = environment.demo ? "DEMO" : "TEST";
  return <small className="environment-note">Môi trường {name} · Giá/tồn và đơn mô phỏng · Không thu tiền</small>;
}
