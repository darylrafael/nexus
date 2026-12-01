import localFont from 'next/font/local';
import './globals.css';

const sansFont = localFont({
  src: './fonts/plus-jakarta-sans-latin.woff2',
  variable: '--font-nexus-sans',
  weight: '200 800',
  display: 'swap',
});

const monoFont = localFont({
  src: './fonts/nexus-mono-latin.woff2',
  variable: '--font-nexus-mono',
  weight: '100 900',
  display: 'swap',
});

const baseUrl =
  process.env.NEXT_PUBLIC_BASE_URL ||
  (process.env.VERCEL_URL ? `https://${process.env.VERCEL_URL}` : 'http://127.0.0.1:3002');

export const metadata = {
  metadataBase: new URL(baseUrl),
  title: {
    default: 'Nexus — IHSG Quantitative Market Intelligence',
    template: '%s | Nexus Market Intelligence',
  },
  description:
    'Autonomous multi-agent IHSG market intelligence, cryptographic pre-open forecast verification, deterministic sector engine, and self-learning RCA audit.',
  openGraph: {
    type: 'website',
    title: 'Nexus — IHSG Quantitative Market Intelligence',
    description:
      'Autonomous pre-market IHSG forecasting, post-market audit scoring, and verified data lineage dashboard.',
    siteName: 'Nexus Market Intelligence',
  },
  twitter: {
    card: 'summary_large_image',
    title: 'Nexus — IHSG Quantitative Market Intelligence',
    description:
      'Autonomous pre-market IHSG forecasting and quantitative audit telemetry for IDX.',
  },
  robots: {
    index: true,
    follow: true,
  },
};

export const viewport = {
  width: 'device-width',
  initialScale: 1,
  viewportFit: 'cover',
};

export default function RootLayout({ children }) {
  return (
    <html
      lang="en"
      data-theme="dark"
      className={`${sansFont.variable} ${monoFont.variable}`}
      suppressHydrationWarning
    >
      <head>
        <script
          dangerouslySetInnerHTML={{
            __html:
              "(function(){try{var t=localStorage.getItem('nexus-theme');if(t==='light'||t==='dark'){document.documentElement.setAttribute('data-theme',t);}}catch(e){}})();",
          }}
        />
      </head>
      <body>{children}</body>
    </html>
  );
}
