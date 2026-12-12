export const environment = {
  production: false,
  // Relative so the dev-server proxy (proxy.conf.json) forwards to FastAPI;
  // works on localhost and on any preview host alike.
  apiUrl: '/api/v1',
};
