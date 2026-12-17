import os, json, requests
from requests_oauthlib import OAuth2Session

config = json.load(open(os.path.dirname(os.path.realpath(__file__)) + '/../../config.json'))
debug = 1

#   Define a function that will be automatically called to save a new Token when it is refreshed
def token_saver(token):
    with open(config['nibe']['token_filename'], 'w') as token_file:
        json.dump(token, token_file)

#   Read the previously-saved Token from file
with open(config['nibe']['token_filename'], 'r') as token_file:
    token = json.load(token_file)

#   Instantiate an OAuth2Session object (a subclass of Requests.Session) that will be used to query the API
#     - The default Client is of type WebApplicationClient, which is what we want; no need to specify that
#     - The 'client_id' was allocated when the Application was Registered
#     - The 'token' was allocated previously; read-in from a file
#     - The 'auto_refresh_url' says what URL to call to obtain a new Access Token using the Refresh Token
#     - The 'auto_refresh_kwargs' specifies which additional arguments need to be passed when refreshing a Token
#     - The 'token_updater' is the function that will persist the new Token whenever it is refreshed
myuplink = OAuth2Session(client_id=config['nibe']['client_id'], token=token, auto_refresh_url='https://api.myuplink.com/oauth/token', auto_refresh_kwargs={'client_id': config['nibe']['client_id'], 'client_secret': config['nibe']['client_secret']}, token_updater=token_saver)

r = myuplink.get('https://api.myuplink.com/v2/devices/' + config['nibe']['device_id'] + '/points')
if r.status_code == requests.codes.ok:
    for data_point in r.json():
        parameter_id = data_point['parameterId']
        parameter_category = data_point['category']
        parameter_name = data_point['parameterName']
        parameter_unit = data_point['parameterUnit']
        parameter_value = data_point['value']
        print('\t\tParameter Id:              ' + str(parameter_id))
        print('\t\t\tCategory:                ' + str(parameter_category))
        print('\t\t\tParameter Name:          ' + str(parameter_name))
        print('\t\t\tParameter Unit:          ' + str(parameter_unit))
        print('\t\t\tParameter Value:         ' + str(parameter_value))

"""
r = myuplink.get('https://api.myuplink.com/v2/devices/' + config['nibe']['device_id'] + '/points')
if r.status_code == requests.codes.ok:
    ids = [40014, 40013, 40004, 43005, 43009, 40071, 40152, 43081, 44071, 44073, 40737, 44069, 44059, 44060, 44061, 44055, 44363, 44058, 40121]
    val = ['U'] * 19
    for j in r.json():
        try:
            idx = ids.index(int(j['parameterId']))
            val[idx] = '%.1f' % j['value']
        except ValueError:
            pass
    if debug: print('Saving Nibe', ':'.join(val))
"""