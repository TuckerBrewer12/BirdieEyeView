export function whenStyled(render: () => void): void {
  const loading = [...document.querySelectorAll<HTMLLinkElement>('link[rel="stylesheet"][href^="/"]')].filter((link) => !link.sheet);
  if (loading.length === 0) {
    render();
    return;
  }
  const settled = loading.map((link) => new Promise((done) => {
    link.addEventListener("load", done);
    link.addEventListener("error", done);
  }));
  void Promise.all(settled).then(render);
}
