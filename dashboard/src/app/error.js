'use client';

import { useEffect } from 'react';

export default function ErrorBoundary({ error, reset }) {
  useEffect(() => {
    // Log safe telemetry without leaking environment or secret variables
    console.error('Nexus Dashboard Runtime Error:', error?.message || 'Unknown error');
  }, [error]);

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
          maxWidth: '540px',
          width: '100%',
          background: 'var(--surface, #181816)',
          border: '1px solid var(--border-default, rgba(255,250,240,0.11))',
          borderRadius: '14px',
          padding: '32px',
          boxShadow: '0 18px 40px -12px rgba(0,0,0,0.65)',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px', marginBottom: '16px' }}>
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="var(--warning-text, #e0af54)" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
            <line x1="12" y1="9" x2="12" y2="13" />
            <line x1="12" y1="17" x2="12.01" y2="17" />
          </svg>
          <h1 style={{ margin: 0, fontSize: '18px', fontWeight: 600 }}>Nexus Telemetry Error</h1>
        </div>
        <p style={{ margin: '0 0 20px 0', fontSize: '13px', color: 'var(--text-secondary, #b5afa4)', lineHeight: 1.6 }}>
          Terjadi kesalahan saat memuat antarmuka analitik pasar. Sistem pipeline backend tetap berjalan normal dan aman.
        </p>
        <div
          style={{
            background: 'var(--surface-well, #272522)',
            padding: '12px 14px',
            borderRadius: '10px',
            fontSize: '12px',
            fontFamily: "var(--font-mono, monospace)",
            color: 'var(--missed-text, #e27171)',
            marginBottom: '24px',
            wordBreak: 'break-word',
          }}
        >
          {error?.message || 'An unexpected rendering error occurred'}
        </div>
        <div style={{ display: 'flex', gap: '12px', flexWrap: 'wrap' }}>
          <button
            type="button"
            onClick={() => reset()}
            style={{
              minHeight: '44px',
              padding: '0 18px',
              fontSize: '12.5px',
              fontWeight: 600,
              background: 'var(--accent-brand, #d48c63)',
              color: '#10100f',
              border: 'none',
              borderRadius: '9999px',
              cursor: 'pointer',
            }}
          >
            Coba Lagi (Retry)
          </button>
          <button
            type="button"
            onClick={() => window.location.reload()}
            style={{
              minHeight: '44px',
              padding: '0 18px',
              fontSize: '12.5px',
              fontWeight: 500,
              background: 'transparent',
              color: 'var(--text-secondary, #b5afa4)',
              border: '1px solid var(--border-default, rgba(255,250,240,0.14))',
              borderRadius: '9999px',
              cursor: 'pointer',
            }}
          >
            Muat Ulang Halaman
          </button>
        </div>
      </div>
    </div>
  );
}
