# Signing Loca-Port releases

This optional plan covers verified publisher signatures for future releases. Loca-Port 1.0.0 builds without paid signing accounts. The current [release workflow](../.github/workflows/release.yml) runs pre-commit checks, packages the app and prepares a draft for new version tags. It does not use signing secrets. Completing account setup alone does not change the packages.

## Choose the publisher

Decide whether you want your personal name or an organization's legal name associated with the downloads. Signing certificates can expose that identity to users. Check each provider's enrollment requirements before paying. The Mac and Windows accounts are independent.

## macOS

1. [Enroll in the Apple Developer Program](https://developer.apple.com/programs/enroll/) with an Apple Account using two-factor authentication. The standard US fee is [US$99 per year](https://developer.apple.com/help/account/membership/program-enrollment). A single membership can cover both Mac architectures.
2. Once approved, sign in under **Xcode → Settings → Accounts**. Select your paid team, open **Manage Certificates**, click **+** and choose **Developer ID Application**. This is the certificate for an app distributed in a DMG outside the Mac App Store. The team Account Holder can also [create it in the developer portal](https://developer.apple.com/help/account/certificates/create-developer-id-certificates/).
3. Run `security find-identity -v -p codesigning` locally. Look for a valid `Developer ID Application: … (TEAMID)` entry. The signing Mac needs the matching private key. If the certificate already exists on another Mac, export that identity with its key from Keychain Access instead of creating another certificate.
4. For local notarization, find your team ID in [Apple Developer membership details](https://developer.apple.com/account/). Generate an [app-specific password](https://support.apple.com/en-us/102654). Run the following command with your own email and team ID, then paste the app-specific password at the secure prompt.

```sh
xcrun notarytool store-credentials "locaport-notary" \
  --apple-id "you@example.com" --team-id "YOURTEAMID"
```

For automated signing, create a GitHub environment named `macos-signing`. Restrict it to protected release tags and require review where available. Follow [GitHub's temporary keychain guide](https://docs.github.com/en/actions/how-tos/deploy/deploy-to-third-party-platforms/sign-xcode-applications). Export the Developer ID Application identity as a password-protected .p12. Store its Base64 contents and export password as separate environment secrets. Use an App Store Connect API key authorized for notarization or dedicated app-specific credentials for the notary step. The local Keychain profile above does not transfer to hosted runners.

Keep the .p12, API private key, passwords and recovery material out of Git, chat, command history, logs and release downloads. Base64 is reversible. Never upload the certificate's private key as a build artifact.

## Windows

For a standalone EXE, one option is [Azure Artifact Signing](https://learn.microsoft.com/en-us/azure/artifact-signing/quickstart) with a **Public Trust** profile. Check eligibility first. Microsoft currently supports individual developers in the US and Canada and organizations in additional countries. The [Basic plan](https://azure.microsoft.com/en-us/products/artifact-signing/) lists US$9.99 per month for up to 5,000 signatures.

For individual validation, Microsoft requires an **Individual** billing account. Its legal name and sold-to address must match your government ID. Microsoft says this billing information appears on the Public Trust certificate profile. Review the identity fields before you publish a signed download.

1. In an eligible Azure subscription, register the `Microsoft.CodeSigning` resource provider and create an Artifact Signing account. Record its account name and regional endpoint.
2. Complete Public Trust identity validation using the legal identity you intend to publish under. Once approved, create a **Public Trust** certificate profile and record its name.
3. In GitHub, create a protected environment named `windows-signing` under **Settings → Environments**. Allow only protected release tags such as `v*`. Configure the repository ruleset so only authorized maintainers can create or change those tags.
4. In Microsoft Entra ID, create an app registration for the release job. Add a federated credential for the GitHub environment. Use the issuer, audience and subject below. Confirm the subject against [GitHub's OIDC reference](https://docs.github.com/en/actions/reference/security/oidc#immutable-subject-claims) if the repository has been transferred, renamed or uses custom claims.
5. Grant the app's service principal the [Artifact Signing Certificate Profile Signer role](https://learn.microsoft.com/en-us/azure/artifact-signing/tutorial-assign-roles) scoped to the intended certificate profile. This avoids keeping a long-lived Azure client secret or Windows private key in GitHub.

| Federated credential field | Value for this repository using GitHub's default immutable subject |
| --- | --- |
| Issuer | `https://token.actions.githubusercontent.com` |
| Audience | `api://AzureADTokenExchange` |
| Subject | `repo:masterzeon@187120900/locaport-desktop@1514382629:environment:windows-signing` |

Keep the Azure tenant ID, subscription ID, application client ID, account name, endpoint and profile name available for the signing job. These identifiers are separate from the approval documents submitted privately to Microsoft.

If Azure is unavailable, evaluate a public Authenticode provider with a hosted signing service. [SignPath Foundation](https://signpath.org/terms) offers a free option for approved open-source projects. Its requirements include prior releases and specific conditions for forks.

## Release integration checklist

These steps still need to be wired into [release.yml](../.github/workflows/release.yml) once the provider and credentials are ready.

- Keep manual test builds independent of paid services. Limit signing to reviewed tags from `main`. Keep signing credentials out of pull request jobs and avoid running downloaded application code while signing credentials are available.
- On both Mac runners, pass the Developer ID Application identity to PyInstaller's `EXE` in [locaport.spec](../tools/locaport.spec) so it signs nested code with the hardened runtime and a secure timestamp. Verify the app signature, package it and sign the final DMG. Submit the signed DMG with `xcrun notarytool submit … --wait`, require an accepted result, then run `xcrun stapler staple` and `xcrun stapler validate` on the DMG. Check the Gatekeeper assessment and open a downloaded copy on a clean Mac. See [Apple's notarization guide](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution).
- On Windows, give only the protected signing job `id-token: write`. Authenticate using [Azure Login](https://github.com/Azure/login) with OIDC and sign the finished EXE with [Azure Artifact Signing Action](https://github.com/Azure/artifact-signing-action). Use SHA-256 and an RFC 3161 timestamp. Require a valid `Get-AuthenticodeSignature` result, the intended publisher and a timestamp. A new file may still trigger [SmartScreen reputation warnings](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation).
- Generate `SHA256SUMS.txt` after all signing and stapling. Upload the verified final files and update the draft's signing statement. A failed required signing step must stop the release. Never silently substitute an unsigned build.
