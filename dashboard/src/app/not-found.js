import Link from 'next/link';

export default function NotFound() {
  return (
    <div
      style={{
        minHeight: '100vh',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: '24px',
        background: 'var(--canvas, #10100f)',
        color: 'var(--text-primary, #f4f1ea)',
        fontFamily: "var(--font-sans, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif)",
      }}
    >
      <div
        style={{
          maxWidth: '480px',
          width: '100%',
          background: 'var(--surface, #181816)',
          border: '1px solid var(--border-default, rgba(255,250,240,0.11))',
          borderRadius: '14px',
          padding: '32px',
          textAlign: 'center',
        }}
      >
        <div style={{ display: 'inline-flex', alignItems: 'center', justifyContent: 'center', gap: '10px', fontSize: '28px', fontWeight: 700, marginBottom: '12px', fontVariantNumeric: 'tabular-nums' }}>
          <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="var(--accent-brand, #d48c63)" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <circle cx="12" cy="12" r="10" />
            <polygon points="16.24 7.76 14.12 14.12 7.76 16.24 9.88 9.88 16.24 7.76" />
          </svg>
          <span>404</span>
        </div>
        <h1 style={{ fontSize: '18px', fontWeight: 600, margin: '0 0 12px 0' }}>Halaman Tidak Ditemukan</h1>
        <p style={{ fontSize: '13px', color: 'var(--text-secondary, #b5afa4)', lineHeight: 1.5, margin: '0 0 24px 0' }}>
          Rute atau sumber daya intelijen pasar yang diminta tidak tersedia di portal Nexus.
        </p>
        <Link
          href="/"
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            minHeight: '44px',
            padding: '0 20px',
            fontSize: '12.5px',
            fontWeight: 600,
            background: 'var(--accent-brand, #d48c63)',
            color: '#10100f',
            textDecoration: 'none',
            borderRadius: '9999px',
          }}
        >
          Kembali ke Dashboard Utama
        </Link>
      </div>
    </div>
  );
}
