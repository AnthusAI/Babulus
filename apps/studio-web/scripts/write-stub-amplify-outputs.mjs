// Writes a stub amplify_outputs.json: the real file comes from a deployed backend, but the build and the browser specs
// only need its shape, so no AWS access or deployed resource is involved.
import { existsSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const target = fileURLToPath(new URL("../amplify_outputs.json", import.meta.url));
if (existsSync(target) && !process.argv.includes("--force")) {
  console.log("amplify_outputs.json already exists; leaving it alone");
} else {
  const outputs = {
    version: "1.4",
    auth: {
      aws_region: "us-east-1",
      user_pool_id: "us-east-1_stub",
      user_pool_client_id: "stub-client",
      identity_pool_id: "us-east-1:stub",
      username_attributes: ["email"],
      standard_required_attributes: ["email"],
      user_verification_types: ["email"],
      unauthenticated_identities_enabled: false,
      password_policy: {
        min_length: 8,
        require_lowercase: true,
        require_numbers: true,
        require_symbols: true,
        require_uppercase: true,
      },
    },
    data: {
      url: "https://stub.appsync-api.us-east-1.amazonaws.com/graphql",
      aws_region: "us-east-1",
      default_authorization_type: "AMAZON_COGNITO_USER_POOLS",
      authorization_types: [],
      model_introspection: { version: 1, models: {}, enums: {}, nonModels: {} },
    },
    storage: { aws_region: "us-east-1", bucket_name: "stub-bucket", buckets: [] },
  };
  writeFileSync(target, `${JSON.stringify(outputs, null, 2)}\n`);
  console.log("wrote a stub amplify_outputs.json");
}
