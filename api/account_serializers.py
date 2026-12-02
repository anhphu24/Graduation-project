from rest_framework import serializers


class RegistrationProfileSerializer(serializers.Serializer):
    family = serializers.CharField(max_length=150, allow_blank=True, required=False)
    given = serializers.CharField(max_length=150, allow_blank=True, required=False)
    family_kana = serializers.CharField(max_length=100, allow_blank=True, required=False)
    given_kana = serializers.CharField(max_length=100, allow_blank=True, required=False)


class RegistrationSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=150)
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    profile = RegistrationProfileSerializer(required=False)

    def validate(self, attrs):
        extras = set(self.initial_data) - set(self.fields)
        if extras:
            raise serializers.ValidationError({key: ['Unexpected field.'] for key in extras})
        profile = self.initial_data.get('profile', {})
        if isinstance(profile, dict):
            extras = set(profile) - set(RegistrationProfileSerializer().fields)
            if extras:
                raise serializers.ValidationError({'profile': {key: ['Unexpected field.'] for key in extras}})
        return attrs


class CustomerProfileSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    family = serializers.CharField(max_length=150, allow_blank=True, required=False)
    given = serializers.CharField(max_length=150, allow_blank=True, required=False)
    family_kana = serializers.CharField(max_length=100, allow_blank=True, required=False)
    given_kana = serializers.CharField(max_length=100, allow_blank=True, required=False)
    email = serializers.EmailField(max_length=150, required=False)
    gender = serializers.CharField(read_only=True)
    role = serializers.CharField(read_only=True)
    shopping_postal_code = serializers.RegexField(r'^\d{3}-?\d{4}$', allow_blank=True, allow_null=True, required=False)
    shopping_prefecture = serializers.CharField(max_length=40, allow_blank=True, allow_null=True, required=False)
    shopping_city = serializers.CharField(max_length=100, allow_blank=True, allow_null=True, required=False)
    shopping_street = serializers.CharField(max_length=255, allow_blank=True, allow_null=True, required=False)
    prioritize_nearby = serializers.BooleanField(required=False)

    def validate(self, attrs):
        extras = set(self.initial_data) - {
            name for name, field in self.fields.items() if not field.read_only
        }
        if extras:
            raise serializers.ValidationError({key: ['Unexpected field.'] for key in extras})
        return attrs
