# This source file is oletools_connector.py.
# Copyright (c) 2021-2026 Splunk Inc.
#
# Licensed under Apache 2.0 (https://www.apache.org/licenses/LICENSE-2.0.txt)

# Python 3 Compatibility imports

# Phantom App imports
import json

import phantom.app as phantom
import requests
from phantom import vault
from phantom.action_result import ActionResult
from phantom.base_connector import BaseConnector

import oletools.oleid
import oletools_consts as consts
from oletools import olevba
from oletools.mraptor import MacroRaptor


class RetVal(tuple):
    def __new__(cls, val1, val2=None):
        return tuple.__new__(RetVal, (val1, val2))


class OletoolsConnector(BaseConnector):
    def __init__(self):

        # Call the BaseConnectors init first
        super().__init__()

        self._state = None

    def _get_error_message_from_exception(self, e):
        """
        Get appropriate error message from the exception.
        :param e: Exception object
        :return: error message
        """
        error_code = consts.ERR_CODE_MSG
        error_msg = consts.ERR_MSG_UNAVAILABLE

        try:
            if hasattr(e, "args"):
                if len(e.args) > 1:
                    error_code = e.args[0]
                    error_msg = e.args[1]
                elif len(e.args) == 1:
                    error_code = consts.ERR_CODE_MSG
                    error_msg = e.args[0]
        except BaseException:
            pass

        try:
            if error_code in consts.ERR_CODE_MSG:
                error_text = f"Error Message: {error_msg}"
            else:
                error_text = f"Error Code: {error_code}. Error Message: {error_msg}"
        except BaseException:
            self.debug_print(consts.PARSE_ERR_MSG)
            error_text = consts.PARSE_ERR_MSG

        return error_text

    def _handle_test_connectivity(self, param):
        # Add an action result object to self (BaseConnector) to represent the action for this param
        action_result = self.add_action_result(ActionResult(dict(param)))

        self.save_progress("Test Connectivity Passed")
        return action_result.set_status(phantom.APP_SUCCESS)

    def _handle_mraptor_scan(self, param):
        self.save_progress(f"In action handler for: {self.get_action_identifier()}")
        action_result = self.add_action_result(ActionResult(dict(param)))
        summary = action_result.update_summary({})

        vault_id = param["vault_id"]

        try:
            success, message, info = vault.vault_info(
                vault_id=vault_id, container_id=self.get_container_id(), trace=True
            )
            if phantom.is_fail(success):
                return action_result.set_status(phantom.APP_ERROR, message)
            info = list(info)
        except Exception as e:
            error_msg = self._get_error_message_from_exception(e)
            return action_result.set_status(phantom.APP_ERROR, error_msg)

        # phantom vault file path
        vault_path = info[0].get("path")
        if not vault_path:
            return action_result.set_status(
                phantom.APP_ERROR, consts.OLETOOLS_ERR_UNABLE_TO_FETCH_FILE
            )

        try:
            oid = oletools.oleid.OleID(vault_path)
            indicators = oid.check()

            result = {"oleid": {}, "mraptor": {}}

            for i in indicators:
                result["oleid"][i.id] = {"id": i.id, "name": i.name, "value": str(i.value)}

            summary["ftype"] = result["oleid"].get("ftype", {}).get("value")

            vba_parser = olevba.VBA_Parser(filename=vault_path)
            if vba_parser.detect_vba_macros():
                vba_code_all_modules = ""
                vba_code_all_modules = vba_parser.get_vba_code_all_modules()

                mraptor = MacroRaptor(vba_code_all_modules)
                mraptor.scan()
                result["mraptor"] = mraptor.__dict__
                summary["suspicious"] = mraptor.suspicious
        except Exception as e:
            error_msg = self._get_error_message_from_exception(e)
            return action_result.set_status(phantom.APP_ERROR, error_msg)

        action_result.add_data(result)

        # Add a dictionary that is made up of the most important values from data into the summary
        if not summary.get("suspicious"):
            summary["suspicious"] = False

        # Return success, no need to set the message, only the status
        # BaseConnector will create a textual message based off of the summary dictionary
        return action_result.set_status(phantom.APP_SUCCESS)

    def handle_action(self, param):
        ret_val = phantom.APP_SUCCESS

        # Get the action that we are supposed to execute for this App Run
        action_id = self.get_action_identifier()

        self.debug_print(f"action_id: {self.get_action_identifier()}")

        if action_id == "test_connectivity":
            ret_val = self._handle_test_connectivity(param)

        elif action_id == "mraptor_scan":
            ret_val = self._handle_mraptor_scan(param)

        return ret_val

    def initialize(self):
        # Load the state in initialize, use it to store data
        # that needs to be accessed across actions
        self._state = self.load_state()
        return phantom.APP_SUCCESS

    def finalize(self):
        # Save the state, this data is saved across actions and app upgrades
        self.save_state(self._state)
        return phantom.APP_SUCCESS


def main():
    import argparse

    import pudb

    pudb.set_trace()

    argparser = argparse.ArgumentParser()

    argparser.add_argument("input_test_json", help="Input Test JSON file")
    argparser.add_argument("-u", "--username", help="username", required=False)
    argparser.add_argument("-p", "--password", help="password", required=False)

    args = argparser.parse_args()
    session_id = None

    username = args.username
    password = args.password

    if username is not None and password is None:
        # User specified a username but not a password, so ask
        import getpass

        password = getpass.getpass("Password: ")

    if username and password:
        try:
            login_url = OletoolsConnector._get_phantom_base_url() + "/login"

            print("Accessing the Login page")
            r = requests.get(login_url, verify=False)
            csrftoken = r.cookies["csrftoken"]

            data = dict()
            data["username"] = username
            data["password"] = password
            data["csrfmiddlewaretoken"] = csrftoken

            headers = dict()
            headers["Cookie"] = "csrftoken=" + csrftoken
            headers["Referer"] = login_url

            print("Logging into Platform to get the session id")
            r2 = requests.post(login_url, verify=False, data=data, headers=headers)
            session_id = r2.cookies["sessionid"]
        except Exception as e:
            print("Unable to get session id from the platform. Error: " + str(e))
            exit(1)

    with open(args.input_test_json) as f:
        in_json = f.read()
        in_json = json.loads(in_json)
        print(json.dumps(in_json, indent=4))

        connector = OletoolsConnector()
        connector.print_progress_message = True

        if session_id is not None:
            in_json["user_session_token"] = session_id
            connector._set_csrf_info(csrftoken, headers["Referer"])

        ret_val = connector._handle_action(json.dumps(in_json), None)
        print(json.dumps(json.loads(ret_val), indent=4))

    exit(0)


if __name__ == "__main__":
    main()
