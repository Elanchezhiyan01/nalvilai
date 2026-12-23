const EARTH_RADIUS_KM = 6371;

/**
 * Compute straight-line (great-circle) distance in kilometres using Haversine.
 * Returns null if any coordinate is null, undefined, or non-finite.
 */
export function distanceKm(lat1, lon1, lat2, lon2) {
  if (
    !Number.isFinite(lat1) ||
    !Number.isFinite(lon1) ||
    !Number.isFinite(lat2) ||
    !Number.isFinite(lon2)
  ) {
    return null;
  }

  const radians = (degrees) => (degrees * Math.PI) / 180;

  const a =
    Math.sin(radians(lat2 - lat1) / 2) ** 2 +
    Math.cos(radians(lat1)) *
      Math.cos(radians(lat2)) *
      Math.sin(radians(lon2 - lon1) / 2) ** 2;

  return EARTH_RADIUS_KM * 2 * Math.asin(Math.sqrt(Math.min(1, a)));
}
