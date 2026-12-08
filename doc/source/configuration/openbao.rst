.. _openbao:

========================================
OpenBao/Hashicorp Vault for internal PKI
========================================

This document describes how to deploy OpenBao or Hashicorp Vault for
internal PKI purposes using the
`StackHPC Hashicorp collection <https://galaxy.ansible.com/stackhpc/hashicorp>`_

OpenBao/Hashicorp Vault may be used as a Certificate Authority to generate certificates for:

* OpenStack internal API
* OpenStack backend APIs
* RabbitMQ

TLS support is described in the :kolla-ansible-doc:`Kolla Ansible documentation
<admin/tls.html>` and the :kayobe-doc:`Kayobe documentation
<configuration/reference/kolla-ansible.html#tls-encryption-of-apis>`.

OpenBao/Hashicorp Vault may also be used as the secret store for Barbican.

.. note::

    StackHPC Kayobe Config's default is OpenBao and this documentation is more
    focused on OpenBao.
    As Hashicorp Vault support will be discontinued from stackhpc/2026.1,
    we highly recommend new deployments use OpenBao.

    To configure Hashicorp Vault instead set ``stackhpc_ca_secret_store: vault``,
    then follow the instruction.

    Migration method can be found at :ref:`Hashicorp Vault to OpenBao migration <vault-bao-migration>`

Background
==========

Our OpenStack environment employs two separate OpenBao instances.
These instances manage the Public Key Infrastructure (PKI) by handling the
creation and issuance of certificates.

- The first OpenBao instance is located on the seed host.
  It handles infrastructure-level certificates, generating the root
  Certificate Authority (CA) and intermediate CA for the second OpenBao.
  The ``secret-store-deploy-seed.yml`` playbook sets up this instance.

- The second OpenBao instance is within the OpenStack
  overcloud, located on the controller nodes. This instance uses the
  intermediate CA from the seed OpenBao to issue application-specific
  certificates. The ``secret-store-deploy-overcloud.yml`` playbook is used
  for its setup. It ensures that all controller nodes trust the
  intermediate CA from the root OpenBao.

The dual OpenBao setup enhances security by protecting the root CA's key. The more
exposed overcloud OpenBao only possesses the intermediate key, ensuring that
the root key remains secure even if the overcloud OpenBao instance is compromised.

Prerequisites
=============

Before beginning the deployment of OpenBao for openstack internal TLS and backend TLS  you should ensure that you have the following.

  * Seed Node or a host to run the vault container on
  * Overcloud controller hosts to install second vault on
  * Ansible Galaxy dependencies installed: ``kayobe control host bootstrap``
  * Python dependencies installed: ``pip install -r kayobe-config/requirements.txt``

By default OpenBao image is not synced from Docker Hub to the local
Pulp. To sync this image, set ``stackhpc_sync_openbao_images`` to ``true``.
The OpenBao deployment configuration will be automatically updated to pull images
from Pulp.

Deployment
==========

Setup OpenBao on the seed node
------------------------------

1. Run secret-store-deploy-seed.yml custom playbook

   .. code-block:: bash

      kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/secret-store/secret-store-deploy-seed.yml

2. Encrypt generated certs/keys with ansible-vault (use proper location of vault password file)

   .. code-block:: bash

      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/openbao/OS-TLS-INT.pem
      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/openbao/seed-openbao-keys.json
      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/openbao/overcloud.key

      # For Hashicorp Vault
      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/vault/OS-TLS-INT.pem
      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/vault/seed-vault-keys.json
      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/vault/overcloud.key

   Or if environments are being used

   .. code-block:: bash

      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/environments/$KAYOBE_ENVIRONMENT/openbao/OS-TLS-INT.pem
      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/environments/$KAYOBE_ENVIRONMENT/openbao/seed-openbao-keys.json
      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/environments/$KAYOBE_ENVIRONMENT/openbao/overcloud.key

      # For Hashicorp Vault
      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/environments/$KAYOBE_ENVIRONMENT/vault/OS-TLS-INT.pem
      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/environments/$KAYOBE_ENVIRONMENT/vault/seed-vault-keys.json
      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/environments/$KAYOBE_ENVIRONMENT/vault/overcloud.key

Setup OpenBao HA on the overcloud hosts
---------------------------------------

1. If using a walled garden, ensure ``no_proxy`` is configured to include the first controller's internal network IP. Append it to the list if necessary.

   .. code-block:: yaml
      :caption: ``inventory/group_vars/overcloud/proxy.yml``

      ---
      no_proxy:
        - "{{ lookup('vars', internal_net_name ~ '_ips')[groups.controllers.0] }}"

   .. code-block:: bash

      kayobe overcloud host configure -t proxy

2. Run secret-store-deploy-overcloud.yml custom playbook

   .. code-block:: bash

      kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/secret-store/secret-store-deploy-overcloud.yml

3. Encrypt overcloud openbao keys (use proper location of vault password file)

   .. code-block:: bash

      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/openbao/overcloud-openbao-keys.json

      # For Hashicorp Vault
      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/vault/overcloud-vault-keys.json


   Or if environments are being used

   .. code-block:: bash

      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/environments/$KAYOBE_ENVIRONMENT/openbao/overcloud-openbao-keys.json

      # For Hashicorp Vault
      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/environments/$KAYOBE_ENVIRONMENT/vault/overcloud-vault-keys.json

Rotating OpenBao certificate on the overcloud hosts
---------------------------------------------------

The certificate for the overcloud OpenBao has an expiry time of one year. While
the cloud won't break if this expires, it will need rotating before new
certificates can be generated for internal PKI. If a OpenBao becomes sealed, it
cannot be unsealed with an expired certificate.

1. Delete the old certificate:

   .. code-block:: bash

      rm $KAYOBE_CONFIG_PATH/openbao/overcloud.crt

      # For Hashicorp Vault
      rm $KAYOBE_CONFIG_PATH/vault/overcloud.crt

   Or if environments are being used

   .. code-block:: bash

      rm $KAYOBE_CONFIG_PATH/environments/$KAYOBE_ENVIRONMENT/openbao/overcloud.crt

      # For Hashicorp Vault
      rm $KAYOBE_CONFIG_PATH/environments/$KAYOBE_ENVIRONMENT/vault/overcloud.crt

2. Generate a new certificate (and key):

   .. code-block:: bash

      kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/secret-store/secret-store-deploy-seed.yml

3. Encrypt generated key with ansible-vault (use proper location of vault password file)

   .. code-block:: bash

      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/openbao/overcloud.key

      # For Hashicorp Vault
      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/vault/overcloud.key

   Or if environments are being used

   .. code-block:: bash

      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/environments/$KAYOBE_ENVIRONMENT/openbao/overcloud.key

      # For Hashicorp Vault
      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/environments/$KAYOBE_ENVIRONMENT/vault/overcloud.key

4. Copy the new certificate to the overcloud hosts. Note, if the old
   certificate has expired this will fail on the unseal step.

   .. code-block:: bash

      kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/secret-store/secret-store-deploy-overcloud.yml

5. Restart the containers to use the new certificate:

   .. code-block:: bash

      kayobe overcloud host command run --command "docker restart openbao" -l controllers

      # For Hashicorp Vault
      kayobe overcloud host command run --command "docker restart vault" -l controllers

6. If sealed, unseal OpenBao:

   .. code-block:: bash

      kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/secret-store/secret-store-unseal-overcloud.yml

Rotating entire CA chain
------------------------

Users can rotate the entire CA chain with
``secret-store-rotate-ca-chain.yml`` playbook. This playbook destroy the old
CA chain then create a new one. This does not tear down existing OpenBao
clusters.

Recommended rotating procedure
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

1. Back up old certificates and keys

   .. code-block:: bash

      # For OpenBao
      cp -r $KAYOBE_CONFIG_PATH/openbao $KAYOBE_CONFIG_PATH/openbao-backup
      # With Kayobe environment
      cp -r $KAYOBE_CONFIG_PATH/environments/$KAYOBE_ENVIRONMENT/openbao $KAYOBE_CONFIG_PATH/environments/$KAYOBE_ENVIRONMENT/openbao-backup

      # For Hashicorp Vault
      cp -r $KAYOBE_CONFIG_PATH/vault $KAYOBE_CONFIG_PATH/vault-backup
      # With Kayobe environment
      cp -r $KAYOBE_CONFIG_PATH/environments/$KAYOBE_ENVIRONMENT/vault $KAYOBE_CONFIG_PATH/environments/$KAYOBE_ENVIRONMENT/vault-backup

2. Back up both seed and overcloud OpenBao

3. Run rotate CA chain playbook

   .. note::

      This playbook requires the version of stackhpc.hashicorp ansible collection
      to be 2.9.1 or higher.

   .. code-block:: bash

      kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/secret-store/secret-store-rotate-ca-chain.yml

4. Confirm new certificates and keys are generated

   Following certificates/keys will be updated under
   ``$KAYOBE_CONFIG_PATH/openbao`` or
   ``$KAYOBE_CONFIG_PATH/environments/$KAYOBE_ENVIRONMENT/openbao``.
   (For Hashicorp Vault, the path is ``$KAYOBE_CONFIG_PATH/vault`` or
   ``$KAYOBE_CONFIG_PATH/environments/$KAYOBE_ENVIRONMENT/vault``)

   - ``OS-TLS-ROOT.pem``
   - ``OS-TLS-INT.crt``
   - ``OS-TLS-INT.pem``
   - ``overcloud.crt`` or ``<kolla_internal_fqdn>.crt`` if ``kolla_internal_fqdn`` is defined
   - ``overcloud.key`` or ``<kolla_internal_fqdn>.key`` if ``kolla_internal_fqdn`` is defined

5. Encrypt files with keys

   .. code-block:: bash

      ansible-vault encrypt --vault-password-file ~/vault.pass OS-TLS-INT.pem
      # if kolla_internal_fqdn is defined
      ansible-vault encrypt --vault-password-file ~/vault.pass <kolla_internal_fqdn>.key
      # else
      ansible-vault encrypt --vault-password-file ~/vault.pass overcloud.key

Rotating CA chain does not stop already deployed root CA certificate continue
validating TLS certificates in use.

Regenerate TLS certificates with new CA chain by following instructions
at :ref:`Certificates generation<certificates-generation>`, then deploy the new
root CA cert and TLS certificates by following instructions at
:ref:`Certificates deployment<openbao-certificates>`.

.. _certificates-generation:

Certificates generation
=======================

.. note::

   Generating certificates will fail if the OpenBao on the overcloud is sealed. This will happen whenever the openbao containers are restarted. To unseal the
   overcloud OpenBao, run:

   .. code-block::

      kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/secret-store/secret-store-unseal-overcloud.yml

Create the external TLS certificates (testing only)
---------------------------------------------------

This method should only be used for testing. For external TLS on production
systems, see :ref:`installing-external-tls-certificates`.

Typically external API TLS certificates should be generated by a organisation's trusted internal or third-party CA.
For test and development purposes it is possible to use OpenBao as a CA for the external API.

1. Run the playbook

   .. code-block:: bash

      kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/secret-store/secret-store-generate-test-external-tls.yml

2. Use ansible-vault to encrypt the PEM bundle in $KAYOBE_CONFIG_PATH/kolla/certificates/haproxy.pem. Commit the PEM bundle to the kayobe configuration.

   .. code-block:: bash

      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/kolla/certificates/haproxy.pem

   Or if environments are being used

   .. code-block:: bash

      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/environments/$KAYOBE_ENVIRONMENT/kolla/certificates/haproxy.pem

Create the internal TLS certificates
------------------------------------

1. Run the playbook

   .. code-block:: bash

      kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/secret-store/secret-store-generate-internal-tls.yml

2. Use ansible-vault to encrypt the PEM bundle in $KAYOBE_CONFIG_PATH/kolla/certificates/haproxy-internal.pem. Commit the PEM bundle and root CA to the kayobe configuration.

   .. code-block:: bash

      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/kolla/certificates/haproxy-internal.pem

   Or if environments are being used

   .. code-block:: bash

      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/environments/$KAYOBE_ENVIRONMENT/kolla/certificates/haproxy-internal.pem

3. If ProxySQL certificates were generated as it was set to be enabled (``kolla_enable_proxysql: true``), encrypt proxysql-key.pem.

   .. code-block:: bash

      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/kolla/certificates/proxysql-key.pem

   Or if environments are being used

   .. code-block:: bash

      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/environments/$KAYOBE_ENVIRONMENT/kolla/certificates/proxysql-key.pem


Create the backend TLS and RabbitMQ TLS certificates
----------------------------------------------------

1. Run the playbook

   .. code-block:: bash

      kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/secret-store/secret-store-generate-backend-tls.yml

2. Use ansible-vault to encrypt the keys in $KAYOBE_CONFIG_PATH/kolla/certificates/<controller>-key.pem. Commit the certificates and keys to the kayobe configuration.

   .. code-block:: bash

      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/kolla/certificates/<controller>-key.pem

   Or if environments are being used

   .. code-block:: bash

      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/environments/$KAYOBE_ENVIRONMENT/kolla/certificates/<controller>-key.pem

.. _openbao-haproxy:

HAProxy integration
===================

It is possible to expose the overcloud OpenBao service via the Kolla Ansible HAProxy load balancer.
This provides a single highly available API endpoint, as well as monitoring of the OpenBao backends when combined with Prometheus.
HAProxy integration is no longer required for generating OpenStack control plane certificates, making it possible to deploy OpenBao and generate certificates before any containers have been deployed by Kolla Ansible.

1. Create the HAProxy config to reverse proxy the OpenBao HA container

   Set the openbao_front to the external VIP address or internal VIP address depending on the installation.
   Set the openbao_back to the IPs of the control nodes.

   Set the following in etc/kayobe/kolla/config/haproxy/services.d/openbao.cfg
   or if environments are being used etc/kayobe/environments/$KAYOBE_ENVIRONMENT/kolla/config/haproxy/services.d/openbao.cfg

   .. code-block::

      # Delete "verify none" if not using self-signed/unknown issuer
      {% raw %}
      frontend openbao_front
         mode tcp
         option tcplog
         bind {{ kolla_internal_vip_address }}:8200
         default_backend openbao_back

      backend openbao_back
         mode tcp
         option httpchk GET /v1/sys/health
         # https://openbao.org/api-docs/system/health/
         # 200: initialized, unsealed, and active
         # 429: standby
         http-check expect rstatus (200|429)

      {% for host in groups['control'] %}
      {% set host_name = hostvars[host].ansible_facts.hostname %}
      {% set host_ip = 'api' | kolla_address(host) %}
         server {{ host_name }} {{ host_ip }}:8200 check check-ssl verify none inter 2000 rise 2 fall 5
      {% endfor %}
      {% endraw %}

   For Hashicorp Vault, set the following in etc/kayobe/kolla/config/haproxy/services.d/vault.cfg
   or if environments are being used etc/kayobe/environments/$KAYOBE_ENVIRONMENT/kolla/config/haproxy/services.d/vault.cfg

   .. code-block::

      # Delete "verify none" if not using self-signed/unknown issuer
      {% raw %}
      frontend vault_front
         mode tcp
         option tcplog
         bind {{ kolla_internal_vip_address }}:8200
         default_backend vault_back

      backend vault_back
         mode tcp
         option httpchk GET /v1/sys/health
         # https://www.vaultproject.io/api-docs/system/health
         # 200: initialized, unsealed, and active
         # 429: standby
         http-check expect rstatus (200|429)

      {% for host in groups['control'] %}
      {% set host_name = hostvars[host].ansible_facts.hostname %}
      {% set host_ip = 'api' | kolla_address(host) %}
         server {{ host_name }} {{ host_ip }}:8200 check check-ssl verify none inter 2000 rise 2 fall 5
      {% endfor %}
      {% endraw %}

2. If HAProxy has not yet been deployed, continue to :ref:`certificates deployment <openbao-certificates>`.
   If HAProxy has been deployed, it may be redeployed with the new OpenBao service configuration:

   .. code-block::

      kayobe overcloud service deploy -t haproxy

.. _openbao-certificates:

Certificates deployment
=======================

.. warning::

   The switch from HTTP to HTTPS during the deployment of internal/backend TLS
   certificates can temporarily disrupt service availability and necessitates a
   restart of all services. During this transition, endpoints may become unreachable
   following the HAProxy restart, persisting until the endpoint catalogue and client
   have been reconfigured to use HTTPS.

Enable the required TLS variables in kayobe and kolla
-----------------------------------------------------

1. If using OpenBao (or Vault) as a CA for the external API, set the following in kayobe-config/etc/kayobe/kolla.yml or if environments are being used etc/kayobe/environments/$KAYOBE_ENVIRONMENT/kolla.yml

   .. code-block::

      # Whether TLS is enabled for the external API endpoints. Default is 'no'.
      kolla_enable_tls_external: yes
      kolla_public_openrc_cacert: "{{ '/etc/pki/tls/certs/ca-bundle.crt' if os_distribution in ['centos', 'rocky'] else '/etc/ssl/certs/ca-certificates.crt' }}"

   See :ref:`tempest-cacert` for information on adding CA certificates to the trust store when running Tempest.

2. Set the following in kayobe-config/etc/kayobe/kolla.yml or if environments are being used etc/kayobe/environments/$KAYOBE_ENVIRONMENT/kolla.yml

   .. code-block::

      # Whether TLS is enabled for the internal API endpoints. Default is 'no'.
      kolla_enable_tls_internal: yes
      kolla_admin_openrc_cacert: "{{ '/etc/pki/tls/certs/ca-bundle.crt' if os_distribution in ['centos', 'rocky'] else '/etc/ssl/certs/ca-certificates.crt' }}"

   See :ref:`os-capacity` for information on adding CA certificates to the trust store when deploying the OpenStack Capacity exporter.

3. Set the following in etc/kayobe/kolla/globals.yml or if environments are being used etc/kayobe/environments/$KAYOBE_ENVIRONMENT/kolla/globals.yml

   .. code-block::

      # Internal TLS configuration
      # Copy the self-signed CA into the kolla containers
      kolla_copy_ca_into_containers: "yes"
      # Use the following trust store within the container
      openstack_cacert: "{{ '/etc/pki/tls/certs/ca-bundle.crt' if os_distribution == 'rocky' else '/etc/ssl/certs/ca-certificates.crt' }}"

      # Backend TLS config
      # Enable backend TLS
      kolla_enable_tls_backend: "yes"

      # If using RabbitMQ TLS:
      rabbitmq_enable_tls: "yes"

4. Deploy OpenStack

   .. code-block:: bash

      kayobe overcloud service deploy

   If VM provisioning fails with an error with this format:

   .. code-block::

      Unable to establish connection to http://<kolla internal vip/fqdn>:9696/v2.0/ports/some-sort-of-uuid: Connection aborted

   Restart the nova-compute container on all hypervisors:

   .. code-block:: bash

      kayobe overcloud host command run --command "systemctl restart kolla-nova_compute-container.service" --become --show-output -l compute

Rolling back to HTTP
--------------------

If the system needs a rollback from HTTPS to HTTP, you can set variable for each TLS to false
then re run ``kayobe overcloud service deploy``.

.. code-block::

   kolla_enable_tls_external: false
   kolla_enable_tls_internal: false
   kolla_enable_tls_backend: false

Once the rollback is done, you may need to delete TLS related HAProxy rules at controller hosts.

.. code-block::

   # Remove TLS related HAProxy rules from all controller hosts
   cd /etc/kolla/haproxy/services.d
   rm neutron-tls-proxy.cfg
   rm glance-tls-proxy.cfg

   # Then restart HAProxy
   systemctl restart kolla-haproxy-container

Pulp TLS
========

.. warning::

   For clouds in production consider the impact of enabling TLS on specific hosts as Docker daemon will be restarted and this will disrupt deployments of Ceph Reef and older.
   As Vault is deprecated and will be removed in future releases this process only works for OpenBao

To enable TLS for Pulp we first need to generate the certificates and then proceed to configure all hosts that use Pulp to add the root CA to their truststore.

.. note::

   Make sure port 443 is open on the seed before enabling pulp TLS.

1. Generate the certificate

   .. code-block::

      kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/pulp/pulp-generate-certificate.yml

2. Encrypt the key

   .. code-block::

      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/pulp/certificates/pulp.key
      or
      ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/environments/$KAYOBE_ENVIRONMENT/pulp/certificates/pulp.key

3. Copy CA to truststore

   .. code-block::

      kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/deployment/copy-ca-to-hosts.yml

4. Enable TLS for Pulp

   .. code-block::
      :caption: $KAYOBE_CONFIG_PATH/pulp.yml

      # Whether to enable TLS for Pulp.
      pulp_enable_tls: true

5. Set CA for docker registry

   .. code-block::
      :caption: $KAYOBE_CONFIG_PATH/container-engine.yml

      # CA of docker registry
      docker_registry_ca: "{{ kayobe_env_config_path ~ '/openbao/OS-TLS-INT.crt' if pulp_enable_tls | bool else '' }}"

6. Perform host configure to reconfigure APT, DNF and docker/podman settings

   .. code-block::

      kayobe seed host configure -t dnf,apt,container-engine

7. Redeploy Pulp

   .. code-block::

      kayobe seed service deploy -t seed-deploy-containers

8. Perform host configure to reconfigure APT, DNF and docker/podman settings

   .. code-block::

      kayobe overcloud host configure -t dnf,apt,container-engine

Barbican integration
====================

Barbican integration depends on :ref:`HAProxy integration <openbao-haproxy>`.

Enable Barbican in kayobe
-------------------------

1. Set the following in kayobe-config/etc/kayobe/kolla.yml or if environments are being used etc/kayobe/environments/$KAYOBE_ENVIRONMENT/kolla.yml

   .. code-block:: yaml

      kolla_enable_barbican: yes

Generate secrets_barbican_approle_secret_id
-------------------------------------------

1. Run ``uuidgen`` to generate secret id
2. Insert into secrets.yml or if environments are being used etc/kayobe/environments/$KAYOBE_ENVIRONMENT/secrets.yml

   .. code-block:: yaml

      secrets_barbican_approle_secret_id: "YOUR-SECRET-GOES-HERE"

Create required configuration in OpenBao
----------------------------------------

1. Run secret-store-deploy-barbican.yml custom playbook

   .. code-block:: bash

      kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/secret-store/secret-store-deploy-barbican.yml

Add secrets_barbican_approle_id to secrets
------------------------------------------

1. Note the role id from playbook output and insert into secrets.yml or if environments are being used etc/kayobe/environments/$KAYOBE_ENVIRONMENT/secrets.yml

   .. code-block:: yaml

      secrets_barbican_approle_role_id: "YOUR-APPROLE-ID-GOES-HERE"

Configure Barbican
------------------

1. Put required configuration in kayobe-config/etc/kayobe/kolla/config/barbican.conf or if environments are being used etc/kayobe/environments/$KAYOBE_ENVIRONMENT/kolla/config/barbican.conf

   .. code-block::

      [secretstore]
      namespace=barbican.secretstore.plugin
      enable_multiple_secret_stores=false
      enabled_secretstore_plugins=vault_plugin

      [vault_plugin]
      vault_url = https://{{ kolla_internal_fqdn }}:8200
      use_ssl = True
      {% raw %}
      ssl_ca_crt_file = {{ openstack_cacert }}
      {% endraw %}
      approle_role_id = {{ secrets_barbican_approle_role_id }}
      approle_secret_id = {{ secrets_barbican_approle_secret_id }}
      kv_mountpoint = barbican

Deploy Barbican
---------------

   .. code-block:: bash

      kayobe overcloud service deploy -t barbican

.. _vault-bao-migration:

Hashicorp Vault to OpenBao Migration
====================================

You can migrate your secret store from Vault to OpenBao by using a playbook.

.. code-block:: bash

   kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/secret-store/vault-bao-migration-all.yml

The playbook runs three playbooks that can be run separately.

1. Migrate seed Vault to OpenBao - ``$KAYOBE_CONFIG_PATH/ansible/secret-store/vault-bao-migration-seed.yml``
2. Migrate overcloud Vault to OpenBao - ``$KAYOBE_CONFIG_PATH/ansible/secret-store/vault-bao-migration-overcloud.yml``
3. Automatically update SKC to target OpenBao - ``$KAYOBE_CONFIG_PATH/ansible/secret-store/vault-bao-migration-change-config.yml``

Seed migration is a single node migration and API calls to seed secret store can be disrupted.
However, end users of OpenStack will not be affected.

Overcloud migration is HA migration and no downtime is expected.

It is recommended to run ``vault-bao-migration-change-config.yml`` after all Vault deployments have been migrated to OpenBao.

.. note::

   Once you are satisfied that OpenBao is operating correctly and have verified
   that everything is working, remove the old Vault and Consul containers and
   their associated volumes from the seed node and overcloud controllers.

   .. code-block:: bash

      kayobe seed host command run --become --command "docker rm vault consul"
      kayobe seed host command run --become --command "docker volume rm vault_file vault_logs consul_data"
      kayobe overcloud host command run --limit controllers --become --command "docker rm vault consul"
      kayobe overcloud host command run --limit controllers --become --command "docker volume rm vault_file vault_logs consul_data"

.. _openbao-cluster-fix:

Restoring an OpenBao cluster
============================

Users can use the ``fix-openbao-overcloud.yml`` playbook to restore an OpenBao cluster.

.. code-block:: bash

   kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/secret-store/fix-openbao-overcloud.yml

.. warning::

   The playbook ``secret-store-deploy-overcloud.yml`` assumes the first
   controller to always be the leader node.
   **DO NOT** run ``secret-store-deploy-overcloud.yml`` alone to fix the
   cluster.
   If the leader OpenBao node (First controller by default) fails, the leader
   role gets transferred to one of the other controllers.
   Without checking which node became the new leader, there is a risk of having
   two separate clusters as a result.

The ``fix-openbao-overcloud.yml`` playbook runs two playbooks

1. ``get-current-raft-leader.yml``
2. ``secret-store-deploy-overcloud.yml``

Users can also follow this procedure to fix the OpenBao cluster manually.

1. Use ``get-current-raft-leader.yml`` playbook to get the index of the leader
   controller.

   .. code-block:: bash

      kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/secret-store/get-current-raft-leader.yml

   The last task "Display the index of the Raft leader" will show the index of
   the new leader controller in the controllers ansible group.

   .. code-block:: bash

      TASK [Display the index of the Raft leader] ***********************************
      Monday 03 August 2026  12:15:02 +0000 (0:00:00.148)       0:00:07.797 *********
      ok: [controller-01] =>
          msg: 'raft_leader_index: 2'
      ok: [controller-02] =>
          msg: 'raft_leader_index: 2'
      ok: [controller-03] =>
          msg: 'raft_leader_index: 2'

2. Run the ``secret-store-deploy-overcloud.yml`` playbook with the index of the new
   leader as an extra variable.

   .. code-block:: bash

      kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/secret-store/secret-store-deploy-overcloud.yml -e raft_leader_index=2
