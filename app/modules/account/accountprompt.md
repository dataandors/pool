

Section 1 :
Just to be clear again, account module in app/modeule/account is where user authentication,authorisation, user management, session management will take place.

1. The model/schema already provided with the framework generated will have to be reworked based on below instructions
 i. users table will have the following attribute
    1 foreign key to the main auth.user table
    2. the table will have the following field [id uuid FK to the auth.user.id,email, first_name,last_name,status which will be active by default for all users, register_time which will be time the user signup,deleted_at will be time when the user is set to be deleted so it will be null by default and when a user is deleted that field will be updated]
  ii. The second table in the account schema will be buyer_contact with the following attributes
      1. id uuid, FK to users table user_id,phone_number,country_code,
         state,lga,postcode,address_line,addres_line,timestamp_tz,date_lastupdated
  iii. Third table will be role table with attributes such as [role_key uuid, role name(1.buyer 2. seller_staff 3.seller_manager 4.seller_owner
       5.ad_admin 6. super_admin), scope_type : can be either buyer or business,requires_mfa should be no by default]
  iv. User_role table : [uuid as PK, user_id as FK from users table,role_key FK from role table, granted_by who grant the user the role user should have
      buyer role by default and if user requires higher it will be granted as a new record by the system_admin,timestamp_tz default to system time, update_date can be null until it is updated, role_expire_tm]
   v. business table : will have [uuid, type of business[goods or services, business status]]
   vi. permission table : table attribute [key PK text,parent key text,kind,description,is_sensitive] this table will have a FK to the role_permission table to come next
   vii. role_permission table : will have the following attribute [role_key it PK/FK linked to role, permission_key PK/FK to the permission table,scope of the permission role,limits will be a json field]

   follow th details provided above and create the model and schema appropriate for these tables describe above, ask me further questions where necessary or when not cleared enough.

Ensure Pydantic methodology is used for the table objects. Do not run the alembic migration now just create the schema/model and make necessary correction in all the libtaries where they have been references, if the scjema structure created is been references in any other module remove them to avoid confusions

Section 2 :
In this section 2 of my prompt instruction I will like to create a table for the Business profiles, just as highlight in the instrcuctions provided below

1. we need to have some further details about business registering on the platform to sell their goods, we need a business profile table with the following attributes, this table will only be populated when the business application has been approved and this table will hold the application information with a staus field of approved or rejected, the attribute will be as follows, it will have FK to the user table and that will be start of business application before the user is giving sellers role in the user_role table
 i. id uuid thats the id of the business
 ii. business type
 iii. business registration date
 iv.  business class (Sole owner, Limited,Enterprise,group)
 v.   Country
 vi.  state
 vii. lga
 iix. address line 1
 ix.  address line 2
 x.   approval flag
 xi.  user_id [FK to the users table of user that entered the application]
 xii. entry_date
 xiii last updated date 
