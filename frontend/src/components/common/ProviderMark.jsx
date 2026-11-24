export function ProviderMark({ provider }) {
  const src = provider.icon ? `https://cdn.simpleicons.org/${provider.icon}` : provider.iconUrl;
  return (
    <span className={`provider-mark provider-${provider.id}`} data-provider={provider.id}>
      {src && (
        <img
          src={src}
          alt=""
          loading="lazy"
          onLoad={(e) => {
            e.currentTarget.parentElement.dataset.logo = 'true';
          }}
          onError={(e) => e.currentTarget.remove()}
        />
      )}
      <span>{provider.mark}</span>
    </span>
  );
}

export default ProviderMark;
