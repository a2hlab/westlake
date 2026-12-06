/*
 * Copyright (c) 2026 Huawei Device Co., Ltd.
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

#ifndef CLI_PERMISISON_MAP_H
#define CLI_PERMISISON_MAP_H

#include <map>
#include <string>
#include <vector>

namespace OHOS {
namespace Security {
namespace AccessToken {

const static std::map<std::string, std::vector<std::string>> g_cliPermissionMap = {
    {
        "ohos.permission.POWER_MANAGER",
        {
            "ohos.permission.POWER_MANAGER",
        }
    },
    {
        "ohos.permission.APPROXIMATELY_LOCATION",
        {
            "ohos.permission.LOCATION",
            "ohos.permission.APPROXIMATELY_LOCATION",
        }
    },
    {
        "ohos.permission.cli.GET_STORAGE_MANAGER",
        {
            "ohos.permission.STORAGE_MANAGER",
        }
    },
    {
        "ohos.permission.cli.resolved",
        {
            "ohos.permission.CAMERA",
        }
    },
    {
        "ohos.permission.cli.POWER_MANAGER",
        {
            "ohos.permission.POWER_MANAGER",
        }
    },
    {
        "ohos.permission.cli.POWER_OPTIMIZATION",
        {
            "ohos.permission.POWER_OPTIMIZATION",
        }
    },
    {
        "ohos.permission.cli.BUNDLE_ACTIVE_INFO",
        {
            "ohos.permission.BUNDLE_ACTIVE_INFO",
        }
    },
    {
        "ohos.permission.cli.WRITE_ACCESSIBILITY_CONFIG_VISION",
        {
            "ohos.permission.WRITE_ACCESSIBILITY_CONFIG",
        }
    },
    {
        "ohos.permission.cli.WRITE_ACCESSIBILITY_CONFIG_HEARING",
        {
            "ohos.permission.WRITE_ACCESSIBILITY_CONFIG",
        }
    },
    {
        "ohos.permission.cli.WRITE_ACCESSIBILITY_CONFIG_ACTION",
        {
            "ohos.permission.WRITE_ACCESSIBILITY_CONFIG",
        }
    },
    {
        "ohos.permission.cli.READ_ACCESSIBILITY_CONFIG_VISION",
        {
            "ohos.permission.READ_ACCESSIBILITY_CONFIG",
        }
    },
    {
        "ohos.permission.cli.READ_ACCESSIBILITY_CONFIG_HEARING",
        {
            "ohos.permission.READ_ACCESSIBILITY_CONFIG",
        }
    },
    {
        "ohos.permission.cli.READ_ACCESSIBILITY_CONFIG_ACTION",
        {
            "ohos.permission.READ_ACCESSIBILITY_CONFIG",
        }
    },
    {
        "ohos.permission.cli.CONTROL_LOCATION_SWITCH",
        {
            "ohos.permission.MANAGE_SECURE_SETTINGS",
            "ohos.permission.CONTROL_LOCATION_SWITCH",
        }
    },
    {
        "ohos.permission.cli.SET_HOTSPOT",
        {
            "ohos.permission.CONNECTIVITY_INTERNAL",
            "ohos.permission.MANAGE_SECURE_SETTINGS",
        }
    },
    {
        "ohos.permission.cli.GET_HOTSPOT",
        {
            "ohos.permission.CONNECTIVITY_INTERNAL",
            "ohos.permission.MANAGE_SECURE_SETTINGS",
        }
    },
    {
        "ohos.permission.cli.START_ABILITY",
        {
            "ohos.permission.START_ABILITIES_FROM_BACKGROUND",
        }
    },
    {
        "ohos.permission.cli.KILL_APP_PROCESSES",
        {
            "ohos.permission.KILL_APP_PROCESSES",
        }
    },
    {
        "ohos.permission.cli.INSTALL_BUNDLE",
        {
            "ohos.permission.INSTALL_BUNDLE",
        }
    },
    {
        "ohos.permission.cli.UNINSTALL_BUNDLE",
        {
            "ohos.permission.UNINSTALL_BUNDLE",
        }
    },
    {
        "ohos.permission.cli.GET_BUNDLE_INFO_PRIVILEGED",
        {
            "ohos.permission.GET_BUNDLE_INFO_PRIVILEGED",
        }
    },
    {
        "ohos.permission.cli.REMOVE_BUNDLE_DATA_AND_CACHE_FILES",
        {
            "ohos.permission.REMOVE_CACHE_FILES",
            "ohos.permission.CLEAN_APPLICATION_DATA",
        }
    },
    {
        "ohos.permission.cli.MANAGE_DISPOSED_APP_STATUS",
        {
            "ohos.permission.MANAGE_DISPOSED_APP_STATUS",
        }
    },
};

} // namespace AccessToken
} // namespace Security
} // namespace OHOS
#endif // CLI_PERMISISON_MAP_H
