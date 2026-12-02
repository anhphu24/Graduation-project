from rest_framework import serializers


class ApiErrorDetailSerializer(serializers.Serializer):
    code = serializers.CharField()
    message = serializers.CharField()
    fields = serializers.JSONField(required=False)


class ApiErrorSerializer(serializers.Serializer):
    error = ApiErrorDetailSerializer()


class LoginRequestSerializer(serializers.Serializer):
    identifier = serializers.CharField(max_length=254, trim_whitespace=True)
    password = serializers.CharField(write_only=True, trim_whitespace=False, allow_blank=False)

    def validate(self, attrs):
        extras = set(self.initial_data) - set(self.fields)
        if extras:
            raise serializers.ValidationError({key: ['Unexpected field.'] for key in extras})
        return attrs

class UserSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    username = serializers.CharField()
    email = serializers.EmailField()

class ProfileSerializer(serializers.Serializer):
    role = serializers.CharField()
    family_kana = serializers.CharField()
    given_kana = serializers.CharField()

class BranchSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    chain_id = serializers.IntegerField()
    name = serializers.CharField()
    address = serializers.CharField()

class SessionSerializer(serializers.Serializer):
    user = UserSerializer()
    profile = ProfileSerializer(allow_null=True)
    branches = BranchSerializer(many=True)
