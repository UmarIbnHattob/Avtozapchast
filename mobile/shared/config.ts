/**
 * Ikkala ilova (mijoz va menejer) uchun umumiy Capacitor sozlamasi.
 * customer/capacitor.config.ts va manager/capacitor.config.ts shu funksiyani chaqiradi.
 *
 * Staging (sinov) serverga ulash: `CAP_SERVER_URL=https://staging.autozapchast.uz npm run sync`
 */
import type { CapacitorConfig } from '@capacitor/cli';

export type Flavor = 'customer' | 'manager';

/** Saytdagi UA belgisi bilan bir xil bo'lishi shart: backend/config/settings.py → MOBILE_APP_UA_TOKEN */
export const APP_UA = 'AutozapchastApp/1.0';

const FLAVORS = {
  customer: {
    appId: 'uz.autozapchast.app',
    appName: 'Autozapchast',
    path: '/',
    color: '#14213D',
  },
  manager: {
    appId: 'uz.autozapchast.manager',
    appName: 'AZ Menejer',
    path: '/manager/',
    color: '#14213D',
  },
} as const;

export function serverOrigin(): string {
  return (process.env.CAP_SERVER_URL || 'https://autozapchast.uz').replace(/\/+$/, '');
}

export function startUrl(flavor: Flavor): string {
  return serverOrigin() + FLAVORS[flavor].path;
}

export function makeConfig(flavor: Flavor): CapacitorConfig {
  const f = FLAVORS[flavor];
  const host = new URL(serverOrigin()).host;
  return {
    appId: f.appId,
    appName: f.appName,
    webDir: 'www',
    backgroundColor: f.color,
    appendUserAgent: `${APP_UA} (${flavor})`,
    loggingBehavior: 'debug',
    server: {
      url: startUrl(flavor),
      androidScheme: 'https',
      iosScheme: 'capacitor',
      cleartext: false,
      // Faqat o'z domenimiz ilova ichida ochiladi; boshqa havolalar (t.me, instagram, xarita) — tizim ilovasida
      allowNavigation: [host, `www.${host}`],
      // Sayt ochilmasa (internet yo'q, server ishlamayapti) — mahalliy sahifa (www/error.html)
      errorPath: 'error.html',
    },
    android: {
      allowMixedContent: false,
      captureInput: false,
      webContentsDebuggingEnabled: false,
      zoomEnabled: false,
    },
    ios: {
      contentInset: 'never',
      scrollEnabled: true,
      allowsLinkPreview: false,
      limitsNavigationsToAppBoundDomains: false,
      preferredContentMode: 'mobile',
    },
    plugins: {
      SplashScreen: {
        launchShowDuration: 2500,
        launchAutoHide: true,
        launchFadeOutDuration: 200,
        backgroundColor: f.color,
        androidScaleType: 'CENTER_CROP',
        showSpinner: false,
        splashFullScreen: false,
        splashImmersive: false,
      },
      // Capacitor 8+ ichki SystemBars: sahifa viewport-fit=cover ishlatadi, env(safe-area-inset-*) to'g'ri keladi
      SystemBars: {
        insetsHandling: 'native',
        initialViewportFitValueHint: 'cover',
        style: 'DARK',
      },
    },
  };
}
