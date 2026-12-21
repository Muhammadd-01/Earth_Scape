# EarthScape — statistical analysis in R on the real sample data (data/samples/).
# Base R only (no packages needed). Run from the project root:  Rscript notebooks/climate_analysis.R
# Status: executed with R 4.6.2 on 2026-12-21; output saved in notebooks/climate_analysis_R_output.txt
# (annual means and wet-day counts match an independent pandas calculation).

daily <- read.csv("data/samples/ghcn_daily_sample_2015_2019.csv", stringsAsFactors = FALSE)
daily$date  <- as.Date(daily$date)
daily$year  <- as.integer(format(daily$date, "%Y"))
daily$month <- as.integer(format(daily$date, "%m"))

cat("Rows per station:\n"); print(table(daily$station_name))

# Annual mean temperature per station (cf. Temperature Analysis MapReduce job)
annual <- aggregate(tavg_c ~ station_name + year, data = daily, FUN = mean)
print(annual)

# Seasonal cycle and a simple harmonic regression per station:
#   tavg = a + b*sin(2*pi*doy/365.25) + c*cos(2*pi*doy/365.25)
daily$doy <- as.integer(format(daily$date, "%j"))
for (st in unique(daily$station_name)) {
  d <- subset(daily, station_name == st & !is.na(tavg_c))
  fit <- lm(tavg_c ~ sin(2 * pi * doy / 365.25) + cos(2 * pi * doy / 365.25), data = d)
  cat(sprintf("\n%s: harmonic model R^2 = %.3f, residual SD = %.2f degC\n", st, summary(fit)$r.squared, sigma(fit)))
  # Days whose residual exceeds 3 SD — the same idea as the platform's z-score anomaly method.
  r <- residuals(fit)
  print(head(d[abs(r) > 3 * sd(r), c("date", "tavg_c")], 10))
}

# Precipitation: wet days (>= 1 mm) per year
daily$wet <- !is.na(daily$prcp_mm) & daily$prcp_mm >= 1
print(aggregate(wet ~ station_name + year, data = daily, FUN = sum))

# Emissions vs. world temperature is NOT tested here: five years of two stations cannot support it.
co2 <- read.csv("data/samples/owid_co2_sample.csv", stringsAsFactors = FALSE)
world <- subset(co2, country == "World" & !is.na(co2))
cat(sprintf("\nWorld CO2: %.0f Mt (%d) -> %.0f Mt (%d)\n", world$co2[1], world$year[1], tail(world$co2, 1), tail(world$year, 1)))
