package orb_test

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"

	"github.com/finos/open-resource-broker/sdk/go/orb"
)

func TestGetProvisioningStatsQuery(t *testing.T) {
	var queries []string
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/api/v1/stats/provisioning" {
			t.Errorf("unexpected path: %s", r.URL.Path)
		}
		queries = append(queries, r.URL.RawQuery)
		w.Header().Set("Content-Type", "application/json")
		json.NewEncoder(w).Encode(map[string]any{})
	}))
	defer srv.Close()

	c, err := orb.NewClient(orb.WithBaseURL(srv.URL), orb.WithAuth(orb.WithNoAuth()))
	if err != nil {
		t.Fatal(err)
	}
	defer c.Close()

	ctx := context.Background()
	if _, err := c.GetProvisioningStats(ctx,
		orb.WithStatsWindow("24h"), orb.WithStatsProvider("aws-prod"), orb.WithStatsTemplate("tpl-1")); err != nil {
		t.Fatal(err)
	}
	if _, err := c.GetProvisioningStats(ctx); err != nil {
		t.Fatal(err)
	}

	if want := "provider_name=aws-prod&template_id=tpl-1&window=24h"; queries[0] != want {
		t.Errorf("query = %q, want %q", queries[0], want)
	}
	if queries[1] != "" {
		t.Errorf("query without options = %q, want empty", queries[1])
	}
}
