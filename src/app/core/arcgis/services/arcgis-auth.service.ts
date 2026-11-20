import { Injectable } from '@angular/core';

import { arcgisConfig } from '@core/arcgis/config/arcgis.config';

@Injectable({ providedIn: 'root' })
export class ArcgisAuthService {
  private readonly sharingUrl = `${arcgisConfig.portalUrl}/sharing`;
  private initialized = false;

  async ensureAuthenticated(): Promise<void> {
    if (this.initialized) {
      return;
    }

    const [{ default: OAuthInfo }, { default: esriId }] = await Promise.all([
      import('@arcgis/core/identity/OAuthInfo.js'),
      import('@arcgis/core/identity/IdentityManager.js'),
    ]);

    const oauthInfo = new OAuthInfo({
      appId: arcgisConfig.clientId,
      portalUrl: arcgisConfig.portalUrl,
      popup: false,
      flowType: 'auto',
    });

    esriId.registerOAuthInfos([oauthInfo]);

    try {
      await esriId.checkSignInStatus(this.sharingUrl);
      this.initialized = true;
      return;
    } catch {
      console.log('[QTSC] OAuth sign-in required. Requesting secure credential.');
    }

    await esriId.getCredential(this.sharingUrl);
    this.initialized = true;
  }

  async authenticate(): Promise<void> {
    await this.ensureAuthenticated();
  }

  reset(): void {
    this.initialized = false;
  }
}
