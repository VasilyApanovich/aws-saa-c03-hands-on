// Where the Courtside API lives, as seen from this page.
//
// `api` is the address that stands in for the leading "/api" of every route:
//   - local preview (tools/webdev.py) and from Lab 8 behind CloudFront: "/api"
//   - Lab 0's public site: "https://<api-id>.execute-api.us-west-2.amazonaws.com/api"
//
// This committed file is the default for local preview only. The site stacks
// (Courtside-SiteV0 in Lab 0, Courtside-Edge in Lab 8) overwrite it at deploy time
// with the platform's real address. Do not put anything else here.
window.COURTSIDE_CONFIG = { api: "/api" };
