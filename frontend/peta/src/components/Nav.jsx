const LINKS = [
  { href: "/", label: "Beranda" },
  { href: "/peta", label: "Peta", active: true },
  { href: "/dashboard", label: "Dashboard" },
  { href: "/docs", label: "API" },
];

export default function Nav() {
  const auth =
    (typeof window !== "undefined" && window.__PETA_AUTH__) || {};
  return (
    <nav className="peta-nav" aria-label="Navigasi utama">
      {LINKS.map((link) => (
        <a
          key={link.label}
          href={link.href}
          className={link.active ? "on" : ""}
          aria-current={link.active ? "page" : undefined}
        >
          {link.label}
        </a>
      ))}
      {auth.user && auth.logoutUrl ? (
        <a
          className="peta-nav-user"
          href={auth.logoutUrl}
          title={`Masuk sebagai ${auth.user} — klik untuk keluar`}
        >
          {auth.user.slice(0, 1).toUpperCase()}
        </a>
      ) : auth.authUrl ? (
        <a className="peta-nav-login" href={auth.authUrl}>
          Masuk SSO
        </a>
      ) : null}
    </nav>
  );
}
