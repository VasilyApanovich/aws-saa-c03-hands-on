// CloudFront Function (cloudfront-js-2.0), viewer request, on the /api/* behaviour.
//
// Every query string is part of the /api/* cache key, because an API answer may
// depend on any of them. Marketing links add parameters the API never reads
// (utm_source=..., fbclid=...), each with a different value, and every new value
// would be a new cache key and a trip to the API. This drops those parameters
// before CloudFront looks in its cache, so they never reach the key or the API.
//
// CloudFront Functions must be JavaScript; it is the one non-Python piece of the
// course's runtime code. Keep it tiny: it runs on every /api/* request.
function handler(event) {
  var request = event.request;
  var qs = request.querystring;
  var names = Object.keys(qs);
  for (var i = 0; i < names.length; i++) {
    var name = names[i].toLowerCase();
    if (name.indexOf('utm_') === 0 || name === 'fbclid' || name === 'gclid') {
      delete qs[names[i]];
    }
  }
  return request;
}
