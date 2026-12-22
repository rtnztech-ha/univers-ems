DOMAIN = 'univers_ems'

CONF_ORGANIZATION_ID = 'organization_id'
CONF_MDM_ID = 'mdm_id'
CONF_SITE_NAME = 'site_name'

# App identifier for the "Univers EMS" app within the Envision app-portal,
# used only to discover the site list during config flow.
APP_ID = '6508dd96-c72f-4c75-85d3-11c6e1380f75'

SENSOR_TYPES = {
    'solar_production': 'Solar Production',
    'grid_import': 'Grid Import',
    'grid_export': 'Grid Export',
    'grid_usage': 'Grid Usage'
}

PRICE_TEXT = {
    'price_fixed_daily_charge': 'Fixed Daily Charge',
    'price_solar_export_rate': 'Solar Export Rate',
    'price_usage_rate': 'Usage Rate'
}


def site_unique_id(organization_id: str, mdm_id: str) -> str:
    """The unique ID of a config entry: one entry per site."""
    return f'{organization_id}_{mdm_id}'
