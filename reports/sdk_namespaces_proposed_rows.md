# Proposed Android SDK namespace rows

The checkout stores the existing registry at `src/shield/apps/sdk_namespaces.json`. The proposed objects use its field order and DEX prefix format.

| SDK | Proposed prefix | Official source | Read date | Confidence and scope |
| --- | --- | --- | --- | --- |
| Paytm All-in-One SDK | `Lcom/paytm/pgsdk/` | [Official Paytm source](https://www.paytmpayments.com/docs/old/all-in-one-sdk/hybrid-apps/flutter) | 2026-11-24 | High for the documented 1.5.3 integration. The Android appendix imports `com.paytm.pgsdk.TransactionManager` and `com.paytm.pgsdk.PaytmOrder`. |
| PhonePe IntentSDK | `Lcom/phonepe/intent/sdk/api/` | [Official PhonePe source](https://developer.phonepe.com/payment-gateway/mobile-app-integration/standard-checkout-mobile/android-sdk/sdk-setup) | 2026-11-24 | High for the API package in the documented IntentSDK 5.4.0 setup. The Kotlin examples import `com.phonepe.intent.sdk.api.PhonePeKt` and `com.phonepe.intent.sdk.api.PhonePeInitException`. |
| Juspay HyperSDK | `Lin/juspay/hypersdk/core/` | [Official Juspay source](https://github.com/juspay/hyper-sdk-react#webview-configuration-callback-optional) | 2026-11-24 | High for the core package used by the official React Native integration. The Kotlin example imports `in.juspay.hypersdk.core.JuspayWebViewConfigurationCallback` using Kotlin's escaped `in` segment. |

## Proposed JSON rows

```json
[
  {
    "prefix": "Lcom/paytm/pgsdk/",
    "library": "Paytm All-in-One SDK",
    "vendor": "Paytm",
    "kind": "payments",
    "source": "https://www.paytmpayments.com/docs/old/all-in-one-sdk/hybrid-apps/flutter"
  },
  {
    "prefix": "Lcom/phonepe/intent/sdk/api/",
    "library": "PhonePe IntentSDK",
    "vendor": "PhonePe",
    "kind": "payments",
    "source": "https://developer.phonepe.com/payment-gateway/mobile-app-integration/standard-checkout-mobile/android-sdk/sdk-setup"
  },
  {
    "prefix": "Lin/juspay/hypersdk/core/",
    "library": "Juspay HyperSDK",
    "vendor": "Juspay",
    "kind": "payments",
    "source": "https://github.com/juspay/hyper-sdk-react#webview-configuration-callback-optional"
  }
]
```
