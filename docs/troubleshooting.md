# Troubleshooting

| What you see | Likely reason | Do this |
|---|---|---|
| Server stops at start with a message about the secret key | Production mode without `HEALTHHALO_SECRET_KEY` | Create one as shown in [.env.example](../.env.example) and keep a copy |
| "Address already in use" | Another copy is running | Close it, or start with `--port 8770` |
| "Invalid host" or an empty page after deployment | The site's name is not allowed | Set `HEALTHHALO_HOSTS` or `HEALTHHALO_PUBLIC_URL` |
| Sign-in works but every page signs you out | HTTPS setting does not match | With a TLS proxy, set `HEALTHHALO_PUBLIC_URL=https://…` |
| "SMS provider not available" (503) | Production mode without a provider | Set the MSG91 or Twilio values. This is by design |
| No code arrives | Template not approved, wrong number, or daily limit reached | Look at the provider's log and at Admin, last events |
| Many people are told "too many attempts" at once | All visitors seem to share the proxy's address | Set `HEALTHHALO_PROXIES`, see [deployment](deployment.md) |
| Delivery status stays "ACCEPTED" | The provider's report does not reach us | Compare the webhook address with `healthhalo webhook-urls` |
| Dashboard says data is not prepared | Dataset folder missing | Run `fetch` and `prepare`, see [install](install.md) |
| "Prediction withheld" | Working as designed | Read the reasons beside it |
| "The models were trained on NMC/graphite" | The battery is outside the tested scope | See [battery selection](battery-selection.md) |
| Tamil has no sound | Speech models not installed, and no Tamil voice in the browser or system | Install a system Tamil voice, or the [optional models](ai-models.md) |
| Microphone refused | The browser needs HTTPS or this computer's own address | Use one of those and allow the microphone |
| "Application Control policy has blocked this file" | Windows policy | Use `python -m …` as in the guides. Do not switch the policy off |
| Database is newer than the program | An older version was started after an update | Start the newer version, or restore the older backup |
| Phone numbers cannot be read | The secret key was changed or lost | Restore the original key |

Arduino and sensor problems are in [hardware.md](hardware.md#troubleshooting). Errors are written to
`data/app/logs/healthhalo.log`, or to the container log. Codes and phone numbers are never logged.
