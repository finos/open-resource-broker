/**
 * getProvisioningStats forwards window, provider_name and template_id as query
 * parameters and sends nothing when none are given.
 */
import { OrbClient } from "../../src/client";

function captureParams(client: OrbClient): Array<Record<string, unknown> | undefined> {
  const seen: Array<Record<string, unknown> | undefined> = [];
  (client as any).http.defaults.adapter = async (config: any) => {
    seen.push(config.params);
    return { status: 200, statusText: "OK", data: {}, headers: {}, config, request: {} };
  };
  return seen;
}

describe("OrbClient.getProvisioningStats", () => {
  it("sends window, provider_name and template_id", async () => {
    const client = await OrbClient.create({ baseUrl: "http://test.invalid" });
    const seen = captureParams(client);

    await client.getProvisioningStats({ window: "24h", provider_name: "aws-prod", template_id: "tpl-1" });

    expect(seen[0]).toEqual({ window: "24h", provider_name: "aws-prod", template_id: "tpl-1" });
  });

  it("sends no params when none are given", async () => {
    const client = await OrbClient.create({ baseUrl: "http://test.invalid" });
    const seen = captureParams(client);

    await client.getProvisioningStats();

    expect(seen[0]).toBeUndefined();
  });
});
