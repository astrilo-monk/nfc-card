export function GoogleUrlHelp() {
  return (
    <details className="text-xs text-ink-500">
      <summary className="cursor-pointer select-none">Where do I find this?</summary>
      <ol className="mt-2 list-decimal space-y-1 pl-4">
        <li>Open Google Maps or search your shop name on Google while signed in as the owner.</li>
        <li>In your Business Profile, choose <b>Ask for reviews</b> (or <b>Get more reviews</b>).</li>
        <li>Copy the link shown (it looks like https://g.page/r/…/review) and paste it here.</li>
      </ol>
      <p className="mt-2">Optional now. You can add it later, or it fills in automatically when you connect Google.</p>
    </details>
  );
}
