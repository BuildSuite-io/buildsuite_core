// Where BuildSuite Field is served (hooks.py FIELD_ROUTE, www/field.py).
import { appUrl } from "@/utils/appRoute";

export const FIELD_ROUTE = "/field";
export const FIELD_APP_NAME = "BuildSuite Field";

// The full app, for "Open full app" in the avatar menu.
export const FULL_APP = { home: appUrl("") };
