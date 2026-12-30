=====
Wazuh
=====

`Wazuh <https://wazuh.com>`_ is a security monitoring platform.
It monitors for:

* Security-related system events.
* Known vulnerabilities (CVEs) in versions of installed software.
* Misconfigurations in system security.

The short version
=================

#. Create an infrastructure VM for the Wazuh manager, and add it to the wazuh-manager group
#. Configure the infrastructure VM with kayobe: ``kayobe infra vm host configure``
#. Edit your config under
   ``$KAYOBE_CONFIG_PATH/inventory/group_vars/wazuh-manager/wazuh-manager``, in
   particular the defaults assume that the ``provision_oc_net`` network will be
   used.
#. Generate secrets: ``kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/deployment/wazuh-secrets.yml``
#. Deploy the Wazuh manager: ``kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/deployment/wazuh-manager.yml``
#. Deploy the Wazuh agents: ``kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/deployment/wazuh-agent.yml``


Wazuh Manager Host
==================

Provision using infra-vms
-------------------------

Provisioning an infra VM for Wazuh Manager.

Kayobe supports :kayobe-doc:`provisioning infra VMs <deployment.html#infrastructure-vms>`.
The following configuration may be used as a guide. Config for infra VMs is documented :kayobe-doc:`here <configuration/reference/infra-vms>`.

Add a Wazuh Manager host to the ``wazuh-manager`` group in ``$KAYOBE_CONFIG_PATH/inventory/hosts``.

.. code-block:: ini

   [wazuh-manager]
   os-wazuh

Add the ``wazuh-manager`` group to the ``infra-vms`` group in ``$KAYOBE_CONFIG_PATH/inventory/groups``.

.. code-block:: ini

   [wazuh-manager]

   [infra-vms:children]
   wazuh-manager

Define VM sizing in ``$KAYOBE_CONFIG_PATH/inventory/group_vars/wazuh-manager/infra-vms``:

.. code-block:: yaml

  ---
  # Memory in MB.
  infra_vm_memory_mb: 16384

  # Number of vCPUs.
  infra_vm_vcpus: 8

  # Capacity of the infra VM data volume.
  infra_vm_data_capacity: "200G"

Optional: define LVM volumes in ``$KAYOBE_CONFIG_PATH/inventory/group_vars/wazuh-manager/lvm``.
``/var/ossec`` often requires greater storage space, and ``/var/lib/wazuh-indexer``
may be beneficial too.

.. code-block:: yaml

  # List of infra VM volume groups. See mrlesmithjr.manage-lvm role for
  # format.
  infra_vm_lvm_groups:
    - vgname: "data"
      disks:
        - "/dev/vdb"
      create: true
      lvnames:
        - lvname: "data"
          size: "100%VG"
          filesystem: "ext4"
          mount: true
          mntp: "/var/ossec"
          create: true


Define network interfaces ``$KAYOBE_CONFIG_PATH/inventory/group_vars/wazuh-manager/network-interfaces``:

(The following is an example - the names will depend on your particular network configuration.)

.. code-block:: yaml

  ---
  # Overcloud provisioning network IP information.
  provision_oc_net_interface: "ens3"


The Wazuh manager may need to be exposed externally, in which case it may require another interface.
This can be done as follows in ``$KAYOBE_CONFIG_PATH/inventory/group_vars/wazuh-manager/network-interfaces``,
with the network defined in ``networks.yml`` as usual.

.. code-block:: yaml

  infra_vm_extra_network_interfaces:
    - "extra_net"

  # External network connectivity on ens2
  extra_net_interface: "ens2"


Follow the Kayobe instructions to :kayobe-doc:`provision the VM <deployment.html#infrastructure-vms>` and configure the host.


Network Setup
-------------

Your wazuh-manager VM needs to have network connection with servers which will have the wazuh-agent installed, preferably it should be in the `provision_oc_net`.


Required ports
--------------

Several services are used for the communication of Wazuh components. Below is the list of default ports used by these services.

+-----------------+-----------+----------------+------------------------------------------------+
|  Component      | Port      | Protocol       | Purpose                                        |
+=================+===========+================+================================================+
|                 | 1514      | TCP (default)  | Agent connection service                       |
+                 +-----------+----------------+------------------------------------------------+
|                 | 1514      | UDP (optional) | Agent connection service (disabled by default) |
+                 +-----------+----------------+------------------------------------------------+
| Wazuh server    | 1515      | TCP            | Agent enrollment service                       |
+                 +-----------+----------------+------------------------------------------------+
|                 | 1516      | TCP            | Wazuh cluster daemon                           |
+                 +-----------+----------------+------------------------------------------------+
|                 | 514       | UDP (default)  | Wazuh Syslog collector (disabled by default)   |
+                 +-----------+----------------+------------------------------------------------+
|                 | 514       | TCP (optional) | Wazuh Syslog collector (disabled by default)   |
+                 +-----------+----------------+------------------------------------------------+
|                 | 55000     | TCP            | Wazuh server RESTful API                       |
+-----------------+-----------+----------------+------------------------------------------------+
|                 | 9200      | TCP            | Wazuh indexer RESTful API                      |
+ Wazuh indexer   +-----------+----------------+------------------------------------------------+
|                 | 9300-9400 | TCP            | Wazuh indexer cluster communication            |
+-----------------+-----------+----------------+------------------------------------------------+
| Wazuh dashboard | 443       | TCP            | Wazuh web user interface                       |
+-----------------+-----------+----------------+------------------------------------------------+


Manually provisioned VM
-----------------------

In cases where you can’t use infra-vms to deploy your wazuh-manager VM but you want to configure
the host using kayobe, here are some tips (note that depending on your setup this doesn't have to always apply):

* Depending on preferences, hosts have to be part of some group in inventory. ``infra-vms`` group still seems like the best choice.
  You can use ``kayobe infra vm host configure`` to configure host in this case.
  The tips below are based on the assumption that infra-vm will be used.
* user ``stack`` with passwordless sudo and access with ssh keys needs to be present on the host.
  It can be achieved in many different ways, depending on your setup.
* lvm configuration should be placed in ``host_vars/<host_name>``
* wazuh-manager hosts have to be part of ``infra-vms`` group (directly or as child)
* The network used on the host needs to be defined in ``networks.yml`` and
  if you have pre-alocated an IP, it should be added to ``network-allocation.yml``.
  For example, if using host with IP 10.10.224.5 in network 10.10.224.0/24 one have to add:


``networks.yml``:

.. code-block:: yaml

    provision_oc_net_cidr: 10.10.224.0/24
    provision_oc_net_allocation_pool_start: 10.10.224.3
    provision_oc_net_allocation_pool_end: 10.10.224.200
    provision_oc_net_gateway: 10.10.224.254


``network-allocation.yml``:

.. code-block:: yaml

    provision_oc_net_ips:
      nesmetprd01: 10.10.224.5

Deploying Wazuh Manager services
================================

Setup
-----

To install a specific version modify the wazuh-ansible entry in ``$KAYOBE_CONFIG_PATH/ansible/requirements.yml``:

.. code-block:: yaml

  roles:
    - name: wazuh-ansible
      src: https://github.com/stackhpc/wazuh-ansible
      version: custom-branch

The default version has been tested and verified, but there is no reason not to use a different one.

Reinstall the role if required:

``kayobe control host bootstrap``

Secrets
-------

Wazuh requires that secrets or passwords are set for itself and the services with which it communicates.
Wazuh secrets playbook is located in ``$KAYOBE_CONFIG_PATH/ansible/deployment/wazuh-secrets.yml``.
Running this playbook will generate and put pertinent security items into secrets
vault file which will be placed in ``$KAYOBE_CONFIG_PATH/deployment/wazuh-secrets.yml``.
If using environments it ends up in ``$KAYOBE_CONFIG_PATH/environments/<env_name>/deployment/wazuh-secrets.yml``
Remember to encrypt!

Wazuh secrets template is located in ``$KAYOBE_CONFIG_PATH/ansible/templates/wazuh-secrets.yml.j2``.
It will be used by wazuh secrets playbook to generate wazuh secrets vault file.


.. code-block:: console

  kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/deployment/wazuh-secrets.yml

.. note:: Use ``ansible-vault`` to view the secrets:

  ``ansible-vault view --vault-password-file ~/vault.password $KAYOBE_CONFIG_PATH/inventory/group_vars/wazuh-manager/deployment/wazuh-secrets.yml``

Wazuh manager configuration
---------------------------

Wazuh manager playbook is located in ``$KAYOBE_CONFIG_PATH/ansible/deployment/wazuh-manager.yml``.
Running this playbook will:

* generate certificates for wazuh-manager
* setup and deploy filebeat on wazuh-manager vm
* setup and deploy wazuh-indexer on wazuh-manager vm
* setup and deploy wazuh-manager on wazuh-manager vm
* setup and deploy wazuh-dashboard on wazuh-manager vm
* copy certificates over to wazuh-manager vm

Wazuh manager variables file is located in ``$KAYOBE_CONFIG_PATH/inventory/group_vars/wazuh-manager/wazuh-manager``.

You may need to modify some of the variables, including:

* wazuh_manager_ip


.. note::

    If you are using multiple environments, and you need to customise Wazuh in
    each environment, create override files in an appropriate directory,
    for example ``$KAYOBE_CONFIG_PATH/environments/production/inventory/group_vars/``.

    Files which values can be overridden (in the context of Wazuh):

    - $KAYOBE_CONFIG_PATH/inventory/group_vars/wazuh/wazuh-manager/wazuh-manager
    - $KAYOBE_CONFIG_PATH/deployment/wazuh-manager.yml
    - $KAYOBE_CONFIG_PATH/inventory/group_vars/wazuh/wazuh-agent/wazuh-agent

You'll need to run ``wazuh-manager.yml`` playbook again to apply customisation.

Configure Wazuh Dashboard's Server Host
---------------------------------------

It is common to want to configure the Wazuh dashboard to serve on a different network than the overcloud provisioning network used for Wazuh's internal communication.

In order to do so, either create or edit the ``$KAYOBE_CONFIG_PATH/environments/<env_name>/inventory/group_vars/wazuh-manager/deployment/wazuh-manager.yml`` configuration file to include the dashboard variable:

.. code-block:: yaml
   :caption: $KAYOBE_CONFIG_PATH/environments/<env_name>/inventory/group_vars/wazuh-manager/deployment/wazuh-manager.yml

    dashboard_server_host: "{{ <network-name-prefix>_net_name | net_ip }}"

For example:

.. code-block:: yaml
   :caption: $KAYOBE_CONFIG_PATH/environments/<env_name>/inventory/group_vars/wazuh-manager/deployment/wazuh-manager.yml

    dashboard_server_host: "{{ public_net_name | net_ip }}"

If this is being added post deployment the user will be required to re-run the ``wazuh-manager.yml`` ansible playbook via the following command:

.. code-block:: bash
   :caption: Deploy or re-run the ``wazuh-manager.yml`` ansible playbook to apply changes made to the configuration.

    kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/deployment/wazuh-manager.yml

More on the deployment of Wazuh dashboard can be found below in the :ref:`subsequent section <Deploy>`.

TLS (optional)
--------------

You can generate your own TLS certificates, otherwise skip this section.
By default, Wazuh Ansible uses `wazuh-cert-tool.sh <https://documentation.wazuh.com/current/user-manual/certificates.html>`__
to automatically
generate certificates for wazuh-indexer (previously Elasticsearch and opendistro)
and wazuh-dashbooard (previously Kibana) using a local CA.
If the certificates directory ``{{ kayobe_env_config_path }}/wazuh``
does not exist, it will generate the following certificates in ``{{ kayobe_env_config_path }}/wazuh/wazuh-certificates/``
(here os-wazuh is set as ``elasticsearch_node_name`` and ``kibana_node_name``:


* Admin certificate for opendistro security
   * admin-key.pem,  admin.pem
* Node certificate
   * os-wazuh-key.pem,  os-wazuh.pem
* HTTP certificate for wazuh-dashboard (port 5601) & wazuh-indexer (port 9200)
   * os-wazuh_http.key, os-wazuh_http.pem
* Root CA certificate
   * root-ca.key  root-ca.pem


It is also possible to use externally generated certificates for
wazuh-dashboard. Customise the ``dashboard_node_name`` variable so that you can
use a separate certificate and key for this service e.g:

.. code-block:: yaml
   :caption: $KAYOBE_CONFIG_PATH/inventory/group_vars/wazuh-manager/wazuh-manager

    dashboard_node_name: "wazuh-dashboard"

You will need to create two files matching the following pattern:

- ``{{ dashboard_node_name }}-key.pem`` for the private key
- ``{{ dashboard_node_name }}.pem`` for the certificate

Drop these files into ``$KAYOBE_CONFIG_PATH/environments/<environment>/wazuh/wazuh-certificates/`` if
using the kayobe environments feature, or ``$KAYOBE_CONFIG_PATH/wazuh/wazuh-certificates/`` if not.
The key for the external certificate should be in PKCS#8 format (in its header it may have BEGIN
PRIVATE KEY instead of BEGIN RSA PRIVATE KEY or BEGIN OPENSSH PRIVATE KEY).

Example OpenSSL rune to convert to PKCS#8:

``openssl pkcs8 -topk8 -nocrypt -in wazuh.key -out wazuh.key.pkcs8``

TODO: document how to use a local certificate. Do we need to override all certificates?

Custom SCA Policies (optional)
------------------------------

Wazuh ships with a large selection of Security Configuration Assessment
rulesets. However, you may find you want to add more. This can be achieved via
`custom policies <https://documentation.wazuh.com/current/user-manual/capabilities/sec-config-assessment/how-to-configure.html>`_.

SKC supports this automatically, just add the policy file from this PR to
``{{ kayobe_env_config_path }}/wazuh/custom_sca_policies``.

.. _Deploy:

Deploy
------

Deploy Wazuh manager:

``kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/deployment/wazuh-manager.yml``

If you are using the wazuh generated certificates,
this will result in the creation of some certificates and keys (in case of custom certs adjust path to it).
Encrypt the keys (and remember to commit to git):

``ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/environments/<environment>/wazuh/wazuh-certificates/*.key $KAYOBE_CONFIG_PATH/environments/<environment>/wazuh/wazuh-certificates/*-key.pem``

If using the kayobe environments feature, otherwise:

``ansible-vault encrypt --vault-password-file ~/vault.pass $KAYOBE_CONFIG_PATH/ansible/wazuh/certificates/certs/*.key $KAYOBE_CONFIG_PATH/ansible/wazuh/certificates/certs/*-key.pem``

.. _wazuh-verification:

Verification
------------

The Wazuh portal should be accessible on port 443 of the Wazuh
manager’s IPs (using HTTPS, with the root CA cert in ``$KAYOBE_CONFIG_PATH/ansible/wazuh/certificates/wazuh-certificates/root-ca.pem``).
The first login should be as the admin user,
with the opendistro_admin_password password in ``$KAYOBE_CONFIG_PATH/deployment/wazuh-secrets.yml``.
This will create the necessary indices.

Troubleshooting

Logs are in ``/var/log/wazuh-indexer/wazuh.log``. There are also logs in the journal.

Disk filled by the indexer queue
--------------------------------

If the Wazuh manager can not connect to the indexer, it queues vulnerability and
inventory data in ``/var/ossec/queue/indexer``, which can grow until the disk is
full. This can happen if a package update upgrades Wazuh and replaces its
configuration. The Wazuh package repository was previously left enabled on Ubuntu,
and on Rocky Linux by older versions of the ``wazuh-ansible`` role, in
``/etc/yum.repos.d/wazuh.repo``.

Compare the installed versions and the indexer settings with the Kayobe
configuration, without changing anything on the Wazuh manager:

``kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/deployment/wazuh-manager.yml --tags prechecks``

This fails if the installed packages are newer than configured, or if the indexer
settings do not match. If the packages are newer, follow the instructions in the
error message. Then run ``wazuh-manager.yml`` in full to correct the
configuration and remove the repository. On Ubuntu, the role ignores
``dashboard_version``, so use a version of the role which matches the installed
version.

This does not delete data which is already queued. Once the manager is connected to
the indexer, stop ``wazuh-manager``, delete everything in
``/var/ossec/queue/indexer`` except for the ``db`` directory, and start it again.
Alerts are not affected, but the queued data can not be recovered. Do not delete
``db``, since the manager then removes entries which are missing from it from the
inventory and vulnerability data in the indexer.

.. _wazuh-retention:

Data retention
--------------

Wazuh itself never deletes old alerts from the Wazuh indexer, which would
eventually fill the disk. To prevent this, ``wazuh-manager.yml`` runs the
``wazuh-retention.yml`` playbook by default. It creates an `Index State
Management policy
<https://documentation.wazuh.com/4.10/user-manual/wazuh-indexer-cluster/index-lifecycle-management.html>`__
which deletes old indices, and applies it to both new and existing indices.

.. warning::

   Indices older than the retention period are permanently deleted. Check that
   the retention period meets any compliance requirements you have before running
   ``wazuh-manager.yml`` on an existing deployment.

To keep all alerts, disable this:

.. code-block:: yaml
   :caption: $KAYOBE_CONFIG_PATH/inventory/group_vars/wazuh-manager/wazuh-manager

    wazuh_retention_enabled: false

This does not remove a policy which has already been created. To stop it from
deleting data, delete the ``kayobe-wazuh-retention`` policy in the Wazuh dashboard,
and remove it from any indices which it manages.

On an existing deployment, first check which retention period would be used and
which indices would be deleted, without making any changes:

``kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/deployment/wazuh-retention.yml --check``

Retention can also be applied without running ``wazuh-manager.yml``:

``kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/deployment/wazuh-retention.yml``

Indices which have already expired are deleted straight away to free disk space.
After that, the indexer deletes indices in the background as they expire. Set
``wazuh_indexer_retention_delete_immediately`` to ``false`` to leave all
deletion to the background job.

Indices can only be deleted based on their age, so the playbook calculates how
many days of data fit in 75% of the filesystem used by the indexer, based on the
average size of the last 30 daily indices. The result is capped at 270
days, and the playbook fails if fewer than 7 days fit. If there is less than 7
days of data to base the calculation on, 90 days is used.

The retention period is calculated again on each run, so it can become shorter if
the amount of alerts increases, and more data is then deleted. Use a fixed
retention period if you need to keep alerts for a certain time. If the disk is too
small, ``wazuh-manager.yml`` fails at this step, after Wazuh has been deployed.

The calculation fails, rather than deleting too much, if older indices are closed or
unavailable, if any nodes are missing from the indexer cluster or it is still
recovering, or if the Wazuh manager has a large amount of data queued for the
indexer. Fix the problem, or use a fixed retention period.

The age of an index is based on when it was created in the indexer. Indices which
were migrated or reindexed recently are kept for the full retention period from then,
even if the alerts are older. The playbook warns about these, since they may fill the
disk.

.. warning::

   Restoring an index from a snapshot keeps its original creation date, so it is
   deleted again if it is older than the retention period. To keep it, restore it
   with a name which does not start with ``wazuh-alerts-``.

Retention is configured using the first host in the ``wazuh-manager`` group. Any
other hosts must be part of the same indexer cluster. If there is more than one
indexer node, ``indexer_cluster_nodes`` must list all of them, including any which
only store data. Otherwise, a missing node is not detected, and alerts may be deleted
too early because its disk is not counted.

The calculation is only done when the playbook is run. Run it again after a few
weeks on a new deployment, and whenever the disk size or the amount of alerts
changes significantly.

To use a fixed retention period instead, set the number of days:

.. code-block:: yaml
   :caption: $KAYOBE_CONFIG_PATH/inventory/group_vars/wazuh-manager/wazuh-manager

    wazuh_indexer_retention_days: 90

Indices which are already managed by another policy, such as one created in the
Wazuh dashboard, are left alone, and are counted as other data when calculating the
retention period. If that policy matches the same indices with the
same priority, the playbook fails without deleting anything. Either delete the
other policy, or increase ``wazuh_indexer_retention_policy_priority``.

See the ``wazuh_indexer_retention_*`` variables in the same file for other options.

.. note::

   This only covers data in the Wazuh indexer. Logs written by the Wazuh manager
   to ``/var/ossec/logs`` are not affected.

Wazuh agents
============

Wazuh agent playbook is located in ``$KAYOBE_CONFIG_PATH/ansible/deployment/wazuh-agent.yml``.

Wazuh agent variables file is located in ``$KAYOBE_CONFIG_PATH/inventory/group_vars/wazuh-agent/wazuh-agent``.

You may need to modify some variables, including:

* wazuh_manager_address

Deploy the Wazuh agents:

``kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/deployment/wazuh-agent.yml``

The Wazuh Agent is deployed to all hosts in the ``wazuh-agent``
inventory group, comprising the ``seed`` group
plus the ``overcloud`` group (containing all hosts in the
OpenStack control plane).

.. code-block:: ini

    [wazuh-agent:children]
    seed
    overcloud

The hosts running Wazuh Agent should automatically be registered
and visible within the Wazuh Manager dashboard.

.. note:: It is good practice to use a `Kayobe deploy hook
  <https://docs.openstack.org/kayobe/latest/custom-ansible-playbooks.html#hooks>`_
  to automate deployment and configuration of the Wazuh Agent
  following a run of ``kayobe overcloud host configure``.

Verification
------------

The Wazuh agents should register with the Wazuh manager. This can be verified via the agents page in Wazuh Portal.
Check CIS benchmark output in agent section.

Wazuh manager removal
---------------------

The following playbook can be used to purge all Wazuh manager components from a host. This is particularly useful for Wazuh manager servers that are not hosted on an infra-vm.

``kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/tools/wazuh-manager-purge.yml``

Additional resources
--------------------

For times when you need to upgrade wazuh with elasticsearch to version with opensearch or you just need to deinstall all wazuh components:
Wazuh purge script: https://github.com/stackhpc/wazuh-server-purge
